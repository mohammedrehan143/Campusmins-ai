import time
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import Conversation, Message, AnswerEvidence, Profile, KnowledgeGap
from app.schemas.chat import ChatRequest, ChatResponse, ConversationResponse, MessageResponse, CitationItem
from app.security.roles import get_current_user
from app.agents.graph import CampusMindAgentWorkflow

router = APIRouter()

@router.post("", response_model=ChatResponse)
def send_chat_message(
    request: ChatRequest,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    start_time = time.time()

    # 1. Get or create conversation
    conv_id = request.conversation_id
    if conv_id:
        conv = db.query(Conversation).filter(
            Conversation.id == conv_id,
            Conversation.user_id == current_user.id
        ).first()
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    else:
        conv = Conversation(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            title=request.message[:40] + ("..." if len(request.message) > 40 else "")
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    # 2. Fetch recent conversation history for follow-up context before recording current turn
    recent_history_rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.desc())
        .limit(6)
        .all()
    )
    conversation_history = [
        {"role": m.role, "content": m.content}
        for m in reversed(recent_history_rows)
    ]

    # 3. Record User Message
    user_msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conv.id,
        role="user",
        content=request.message
    )
    db.add(user_msg)
    db.commit()

    # 4. Execute LangGraph Agentic Reasoning Workflow
    workflow = CampusMindAgentWorkflow(db)
    agent_output = workflow.run(
        query=request.message,
        department_id=request.department_id,
        document_category=request.document_category,
        academic_year=request.academic_year,
        conversation_history=conversation_history,
    )

    latency_ms = int((time.time() - start_time) * 1000)

    final_answer = agent_output["final_answer"]
    answer_status = agent_output["answer_status"]

    # Record Knowledge Gap for unsupported institutional queries (never for greetings or retrieval errors)
    if answer_status == "unsupported" and agent_output.get("intent") != "conversational":
        norm_query = " ".join(request.message.lower().split())[:500]
        if norm_query:
            existing_gap = (
                db.query(KnowledgeGap)
                .filter(KnowledgeGap.normalized_query == norm_query, KnowledgeGap.status == "open")
                .first()
            )
            if existing_gap:
                existing_gap.occurrence_count = (existing_gap.occurrence_count or 1) + 1
                existing_gap.conversation_id = conv.id
                existing_gap.missing_detail = final_answer
                existing_gap.admin_notified = True
            else:
                db.add(KnowledgeGap(
                    id=str(uuid.uuid4()),
                    query=request.message,
                    normalized_query=norm_query,
                    missing_detail=final_answer,
                    user_id=current_user.id,
                    conversation_id=conv.id,
                    status="open",
                    occurrence_count=1,
                    admin_notified=True,
                ))
            db.commit()
        if "forwarded to the college administrator" not in final_answer.lower() and "forwarded this information gap" not in final_answer.lower():
            final_answer = f"{final_answer}\n\nI've forwarded this information gap to the administrator for review."

    # 4. Record Assistant Message
    assistant_msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conv.id,
        role="assistant",
        content=final_answer,
        answer_status=answer_status,
        reasoning_steps=agent_output["reasoning_steps"],
        latency_ms=latency_ms
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    # 5. Record Citations in AnswerEvidence
    citations_response: List[CitationItem] = []
    for cit in agent_output.get("citations", []):
        evidence_record = AnswerEvidence(
            id=str(uuid.uuid4()),
            message_id=assistant_msg.id,
            document_id=cit["document_id"],
            page_number=cit["page_number"],
            relevance_score=cit["relevance_score"],
            citation_metadata={
                "title": cit["document_title"],
                "filename": cit.get("filename"),
                "section": cit.get("section_title"),
                "snippet": cit["snippet"],
                "academic_year": cit.get("academic_year"),
                "version": cit.get("version"),
                "source_url": cit.get("source_url"),
            }
        )
        db.add(evidence_record)
        citations_response.append(CitationItem(
            document_id=cit["document_id"],
            document_title=cit["document_title"],
            filename=cit.get("filename"),
            page_number=cit["page_number"],
            section_title=cit.get("section_title"),
            relevance_score=cit["relevance_score"],
            snippet=cit["snippet"],
            academic_year=cit.get("academic_year"),
            version=cit.get("version"),
            source_url=cit.get("source_url"),
        ))
    db.commit()

    return ChatResponse(
        conversation_id=conv.id,
        message_id=assistant_msg.id,
        role="assistant",
        answer=final_answer,
        answer_status=answer_status,
        citations=citations_response,
        reasoning_steps=agent_output["reasoning_steps"],
        latency_ms=latency_ms
    )

@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    convs = db.query(Conversation).filter(Conversation.user_id == current_user.id).order_by(Conversation.updated_at.desc()).all()
    res = []
    for c in convs:
        count = db.query(Message).filter(Message.conversation_id == c.id).count()
        res.append(ConversationResponse(
            id=c.id,
            title=c.title,
            user_id=c.user_id,
            created_at=c.created_at,
            updated_at=c.updated_at,
            message_count=count
        ))
    return res

@router.get("/conversations/{conversation_id}/messages", response_model=List[MessageResponse])
def get_conversation_messages(
    conversation_id: str,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id
    ).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    messages = db.query(Message).filter(Message.conversation_id == conversation_id).order_by(Message.created_at.asc()).all()
    results = []
    for m in messages:
        cits = []
        if m.role == "assistant":
            evs = db.query(AnswerEvidence).filter(AnswerEvidence.message_id == m.id).all()
            for ev in evs:
                meta = ev.citation_metadata or {}
                cits.append(CitationItem(
                    document_id=ev.document_id,
                    document_title=meta.get("title", "Document"),
                    filename=meta.get("filename"),
                    page_number=ev.page_number,
                    section_title=meta.get("section"),
                    relevance_score=ev.relevance_score,
                    snippet=meta.get("snippet", ""),
                    academic_year=meta.get("academic_year"),
                    version=meta.get("version"),
                    source_url=meta.get("source_url"),
                ))
        results.append(MessageResponse(
            id=m.id,
            conversation_id=m.conversation_id,
            role=m.role,
            content=m.content,
            answer_status=m.answer_status or "grounded",
            reasoning_steps=m.reasoning_steps or [],
            latency_ms=m.latency_ms or 0,
            citations=cits,
            created_at=m.created_at
        ))
    return results

@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id
    ).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    
    db.delete(conv)
    db.commit()
    return None
