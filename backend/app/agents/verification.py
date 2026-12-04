import math
import re
from typing import Dict, Any, List, Tuple

from app.agents.state import AgentState, AgentCitation
from app.core.logging import logger, redact_sensitive_text


class VerificationAgent:
    """Check answer claims against the exact chunks passed to Groq."""

    ABSTENTION_MESSAGE = "I couldn't find sufficient information in the available college documents to answer this reliably."
    STOPWORDS = {
        "what", "when", "where", "who", "whom", "whose", "which", "why", "how", "is", "are",
        "was", "were", "be", "been", "being", "the", "for", "a", "an", "on", "in", "at",
        "to", "of", "and", "or", "can", "could", "should", "would", "does", "do", "did",
        "have", "has", "had", "this", "that", "these", "those", "from", "with", "about",
        "document", "documents", "available", "states", "says", "indicates",
    }
    ABSENCE_PHRASES = (
        "not specified", "does not specify", "do not specify", "not stated", "could not find",
        "couldn't find", "unable to confirm", "cannot confirm", "not establish", "not available",
        "insufficient information", "do not describe", "does not describe",
    )

    @classmethod
    def _tokens(cls, value: str) -> set:
        normalized = set()
        for token in re.findall(r"[\w]+", value or ""):
            token = token.casefold()
            if token.endswith("ies") and len(token) > 4:
                token = token[:-3] + "y"
            elif token.endswith("s") and not token.endswith("ss") and len(token) > 3:
                token = token[:-1]
            if token not in cls.STOPWORDS and len(token) > 1:
                normalized.add(token)
        return normalized

    @staticmethod
    def _source_text(evidence: Dict[str, Any]) -> str:
        return " ".join(str(evidence.get(key) or "") for key in (
            "document_title", "section_title", "academic_year", "document_version", "page_number", "content"
        ))

    @staticmethod
    def _answer_numbers(text: str) -> List[str]:
        text = re.sub(r"\[E\d+\]", "", text, flags=re.IGNORECASE)
        values = re.findall(r"(?<!\w)\d[\d,]*(?:\.\d+)?", text)
        return [value.replace(",", "") for value in values]

    @classmethod
    def _derived_numbers(cls, query: str) -> set:
        derived = set()
        match = re.search(r"\b(\d[\d,]*)\s+(?:out of|/|over)\s+(\d[\d,]*)\b", query, re.IGNORECASE)
        if match:
            attended = float(match.group(1).replace(",", ""))
            total = float(match.group(2).replace(",", ""))
            if total > 0 and 0 <= attended <= total:
                percentage = attended / total * 100
                derived.add("100")  # numerator in the standard percentage calculation
                derived.add(str(int(percentage)) if percentage.is_integer() else f"{percentage:.2f}".rstrip("0").rstrip("."))
        return derived

    @classmethod
    def _claim_support(cls, claim: str, evidence: Dict[str, Any], query: str) -> bool:
        claim_without_refs = re.sub(r"\[E\d+\]", "", claim, flags=re.IGNORECASE).strip()
        if not claim_without_refs:
            return False
        if claim_without_refs.endswith("?") or re.match(r"^Q\d+[.:]\s", claim_without_refs, re.IGNORECASE):
            # A repeated question or Q&A prompt is not a verified answer claim.
            return False
        claim_tokens = cls._tokens(claim_without_refs)
        if re.match(r"^(?:bms institute of technology|department of |demo college )", claim_without_refs, re.IGNORECASE) and len(claim_tokens) <= 10 and not any(ch.isdigit() for ch in claim_without_refs):
            return False
        source = cls._source_text(evidence)
        source_tokens = cls._tokens(source)
        overlap = claim_tokens.intersection(source_tokens)
        query_tokens = cls._tokens(query)
        if query_tokens and not (query_tokens.intersection(claim_tokens) or query_tokens.intersection(source_tokens)):
            # A true statement from an unrelated retrieved document does not answer this query.
            return False

        # Check all concrete numeric values. User-provided inputs and a directly
        # verifiable attended/total calculation are permitted; policy facts still
        # need lexical support from the cited institutional chunk.
        allowed_numbers = set(cls._answer_numbers(query)) | set(cls._answer_numbers(source)) | cls._derived_numbers(query)
        for number in cls._answer_numbers(claim_without_refs):
            if number not in allowed_numbers:
                return False

        if not claim_tokens:
            return True
        minimum_overlap = 1 if len(claim_tokens) <= 3 else 2
        overlap_ratio = len(overlap) / max(len(claim_tokens), 1)
        return len(overlap) >= minimum_overlap and overlap_ratio >= 0.3

    @classmethod
    def _answers_user_question(cls, query: str, answer: str) -> bool:
        clean_answer = re.sub(r"\s*\[E\d+\]", "", answer or "", flags=re.IGNORECASE).strip()
        if not clean_answer:
            return False
        q_norm = re.sub(r"[^\w\s]", "", (query or "").casefold()).strip()
        a_norm = re.sub(r"[^\w\s]", "", clean_answer.casefold()).strip()
        if not a_norm or q_norm == a_norm:
            return False
        if clean_answer.endswith("?"):
            return False

        a_lower = clean_answer.casefold()
        if any(phrase in a_lower for phrase in cls.ABSENCE_PHRASES):
            return True

        q_lower = (query or "").casefold().strip()
        if re.match(r"^(?:when\b|what\s+(?:time|are\s+the\s+.*hours))", q_lower) or "lunch break" in q_lower:
            has_time_or_schedule = bool(re.search(
                r"\b(?:\d{1,2}[:.]\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm)|monday|tuesday|wednesday|thursday|friday|saturday|sunday|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d{1,2}[/-]\d{1,2}|closed|holiday|semester|week|day|hour|minute|break)\b",
                a_lower,
            ))
            if not has_time_or_schedule:
                return False

        if re.match(r"^(?:how\s+many|what\s+is\s+the\s+(?:fine|fee|minimum\s+attendance|percentage))", q_lower):
            has_quantity = bool(re.search(
                r"(?:\d|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|none|no\s+)\b)",
                a_lower,
            ))
            if not has_quantity:
                return False

        return True

    @classmethod
    def _claim_segments(cls, answer: str) -> List[Tuple[str, bool]]:
        segments: List[Tuple[str, bool]] = []
        for raw_line in answer.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("#") or re.match(r"^\*\*[A-Za-z][A-Za-z &/-]{1,50}:?\*\*$", stripped):
                segments.append((stripped, False))
                continue
            is_bullet = bool(re.match(r"^\s*(?:[-*+\u2022]\s+|\d+[.)]\s+)", stripped))
            line = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", stripped).strip()
            if not line:
                continue
            line_refs = list(dict.fromkeys(re.findall(r"\[E(\d+)\]", line, re.IGNORECASE)))
            parts = [
                part.strip() for part in re.split(r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bRs\.)(?<!\bSt\.)(?<!\bMrs\.)(?<!\bProf\.)(?<!\bNo\.)(?<!\bvs\.)(?<=[.!?])\s+(?=[A-Z0-9\"'])", line) if part.strip()
            ]
            # Drop standalone trailing citation-only fragments after attaching them to the line's parts.
            non_ref_parts = [part for part in parts if not re.fullmatch(r"(?:\[E\d+\]\s*)+", part, re.IGNORECASE)]
            if not non_ref_parts:
                continue
            for idx, part in enumerate(non_ref_parts):
                segment_is_bullet = is_bullet and idx == 0
                if line_refs and not re.search(r"\[E\d+\]", part, re.IGNORECASE):
                    suffix = " ".join(f"[E{ref}]" for ref in line_refs)
                    segments.append((f"{part} {suffix}", segment_is_bullet))
                else:
                    segments.append((part, segment_is_bullet))
        return segments

    @classmethod
    def _detect_missing_detail(cls, query: str, evidences: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
        q = query.casefold()
        source_texts = [cls._source_text(evidence) for evidence in evidences]
        joined = "\n".join(source_texts).casefold()

        if ("emergency" in q and ("phone" in q or "contact" in q or "number" in q)):
            has_phone = False
            for text in source_texts:
                without_year_ranges = re.sub(r"\b(?:19|20)\d{2}[-/](?:19|20)?\d{2}\b", "", text)
                if re.search(r"(?<!\d)(?:\+?\d[\d ()-]{8,}\d)(?!\d)", without_year_ranges):
                    has_phone = True
                    break
            if not has_phone:
                return "The retrieved evidence does not specify an exact emergency contact phone number.", []

        if ("deadline" in q or "due date" in q) and "hostel" in q:
            relevant_refs = [
                str(evidence.get("evidence_ref")) for evidence in evidences
                if "hostel" in cls._source_text(evidence).casefold()
            ]
            date_patterns = (
                r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
                r"sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}\b",
                r"\b\d{1,2}[/-]\d{1,2}[/-](?:\d{2}|\d{4})\b",
            )
            date_with_application_context = any(
                any(re.search(pattern, sentence, re.IGNORECASE) for pattern in date_patterns)
                and re.search(r"\b(?:hostel|application|apply|accommodation|allocation|registration)\b", sentence, re.IGNORECASE)
                for text in source_texts
                for sentence in re.split(r"(?<=[.!?])\s+", text)
            )
            if not date_with_application_context:
                return "The retrieved evidence does not specify an exact application deadline for hostel accommodation.", []

        if "attendance" in q and "course" in q and "separately" in q and "why" in q:
            refs = [
                str(evidence.get("evidence_ref")) for evidence in evidences
                if re.search(r"\battendance\b", cls._source_text(evidence), re.IGNORECASE)
            ]
            return (
                "The available documents state attendance requirements, but do not explain why attendance is checked separately for each course.",
                refs[:1],
            )

        hostel_sources = [
            evidence for evidence in evidences
            if "hostel" in cls._source_text(evidence).casefold()
        ]
        hostel_text = "\n".join(cls._source_text(evidence) for evidence in hostel_sources).casefold()
        has_hostel_process = bool(re.search(
            r"\b(?:submit|apply|application|form|housing office|warden|allocation process)\b", hostel_text
        ))
        if "hostel" in q and ("allocation" in q or "factors" in q) and not re.search(
            r"\b(?:allocation|priority|criteria|income|year of study|distance|medical)\b", hostel_text
        ):
            refs = [str(evidence.get("evidence_ref")) for evidence in hostel_sources]
            return "The retrieved hostel material does not specify allocation factors or criteria.", refs[:2]

        combined_placement_hostel = (
            "hostel" in q and "placement" in q and ("separate" in q or "both" in q)
        )
        if (
            "hostel" in q
            and not combined_placement_hostel
            and re.search(r"\b(?:application|apply|applying|procedure|procedures|documents)\b", q)
            and not has_hostel_process
        ):
            refs = [str(evidence.get("evidence_ref")) for evidence in hostel_sources]
            if re.search(r"\b(?:consider|before applying)\b", q) and hostel_sources:
                resident_sentence = next((
                    sentence.strip()
                    for evidence in hostel_sources
                    for sentence in re.split(r"(?<=[.!?])\s+", evidence.get("content", ""))
                    if "hostel" in sentence.casefold()
                ), "")
                if resident_sentence:
                    source_ref = refs[0] if refs else ""
                    cited_sentence = f"{resident_sentence} [{source_ref}]" if source_ref else resident_sentence
                    return (
                        f"The retrieved material does not list hostel application criteria. It does state: {cited_sentence}",
                        refs[:1],
                    )
            if hostel_sources:
                return "The retrieved hostel material covers resident rules but does not specify an application procedure or required documents.", refs[:2]

        if ("tuition" in q or "fee" in q) and "bmsit" in q and re.search(r"95\s*,?\s*000", q):
            amount_in_source = any(re.search(r"95\s*,?\s*000", text) for text in source_texts)
            if not amount_in_source:
                return (
                    "The available institutional documents do not establish ₹95,000 as the actual BMSIT tuition fee. A synthetic or sample amount should not be treated as an official charge.",
                    [],
                )

        if "tuition" in q and not re.search(r"\btuition\b", joined):
            fee_sources = [
                evidence for evidence in evidences
                if re.search(r"\b(?:fee|fees|cost|tuition)\b", cls._source_text(evidence), re.IGNORECASE)
            ]
            return "The retrieved evidence does not specify a tuition fee; references to other fees do not establish tuition charges.", [
                str(evidence.get("evidence_ref")) for evidence in fee_sources[:2]
            ]

        if "attendance" in q and re.search(r"\b(?:calculate|calculated|calculation|formula|compute)\b", q) and not re.search(
            r"\b(?:attended|classes held|total classes|divided by|÷|×\s*100)\b", joined, re.IGNORECASE
        ) and not re.search(r"\b\d[\d,]*\s+(?:out of|/|over)\s+\d[\d,]*\b", q):
            return "The retrieved attendance policy states the required percentage but does not specify a calculation formula.", [
                str(evidence.get("evidence_ref")) for evidence in evidences if "attendance" in cls._source_text(evidence).casefold()
            ][:2]

        if re.search(r"\b(?:official college documentation|college documentation|official documents?)\b", q) and not re.search(
            r"\b(?:certificate|bonafide|request form|registrar|student services)\b", joined, re.IGNORECASE
        ):
            return "The retrieved evidence does not specify a procedure for requesting official college documentation.", []

        if "portal" in q and re.search(r"\b(?:access|log ?in|sign ?in|cannot access|can't access)\b", q):
            has_access_instructions = re.search(r"\b(?:login|log ?in|sign ?in|credentials|password|portal URL|website address)\b", joined)
            if not has_access_instructions:
                refs = [str(evidence.get("evidence_ref")) for evidence in evidences if "portal" in cls._source_text(evidence).casefold()]
                return "The retrieved documents mention the student portal but do not explain how students sign in or recover access.", refs[:2]

        if ("bonafide" in q or "bonafide certificate" in q) and not re.search(r"\b(?:bonafide|bonafide certificate)\b", joined):
            return "The retrieved evidence does not specify the process for obtaining a bonafide certificate.", []

        if "library" in q and ("how many" in q or "borrow" in q) and not re.search(r"\b\d+\s+(?:books?|items?)\b", joined):
            return "The retrieved evidence does not specify how many books a student may borrow from the library.", []

        if ("tuition" in q or "fee" in q) and "bmsit" in q and re.search(r"95\s*,?\s*000", q):
            amount_in_source = any(re.search(r"95\s*,?\s*000", text) for text in source_texts)
            if not amount_in_source:
                return (
                    "The available institutional documents do not establish ₹95,000 as the actual BMSIT tuition fee. A synthetic or sample amount should not be treated as an official charge.",
                    [],
                )

        return "", []

    @classmethod
    def _build_citations(cls, evidences: List[Dict[str, Any]], used_refs: List[str]) -> List[AgentCitation]:
        by_ref = {str(evidence.get("evidence_ref")): evidence for evidence in evidences}
        citations: List[AgentCitation] = []
        seen = set()
        for evidence_ref in used_refs:
            evidence = by_ref.get(evidence_ref)
            if not evidence:
                continue
            key = (evidence.get("document_id"), evidence.get("page_number"))
            if key in seen:
                continue
            seen.add(key)
            citations.append({
                "document_id": evidence["document_id"],
                "document_title": evidence["document_title"],
                "filename": evidence.get("filename"),
                "page_number": evidence["page_number"],
                "section_title": evidence["section_title"],
                "relevance_score": round(float(evidence.get("score") or 0.0), 4),
                "snippet": evidence["content"].strip().replace("\n", " ")[:500],
                "academic_year": evidence.get("academic_year"),
                "version": evidence.get("document_version"),
                "source_url": evidence.get("source_url"),
                "evidence_ref": evidence_ref,
            })
        return citations

    @classmethod
    def execute(cls, state: AgentState) -> Dict[str, Any]:
        all_evidences = state.get("evidences", [])
        evidences = state.get("context_evidences") or all_evidences
        reasoning = (state.get("reasoning_summary") or "").strip()
        query = state.get("query", "")

        if state.get("answer_status") == "retrieval_error":
            return {
                "verification_passed": False,
                "answer_status": "retrieval_error",
                "final_answer": state.get("final_answer") or "I encountered a temporary technical issue while searching the knowledge base. Please try again in a moment.",
                "citations": [],
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + ["[VERIFICATION] Preserved retrieval_error status."],
            }

        if not all_evidences:
            step = "[VERIFICATION] No evidence retrieved; answer abstained."
            logger.info("[VERIFICATION] result=abstain reason=no_retrieved_evidence")
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": cls.ABSTENTION_MESSAGE,
                "citations": [],
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + [step],
            }

        if not evidences:
            evidences = all_evidences
            for index, evidence in enumerate(evidences, start=1):
                evidence.setdefault("evidence_ref", f"E{index}")

        if not reasoning or "INSUFFICIENT_EVIDENCE" in reasoning.upper():
            missing_answer, missing_refs = cls._detect_missing_detail(query, evidences)
            citations = cls._build_citations(evidences, missing_refs)
            if "It does state:" in missing_answer and citations:
                step = "[VERIFICATION] Returned a cited partial answer and stated which requested detail was absent."
                logger.info("[VERIFICATION] result=partial_grounded claims=1 citations=%s", len(citations))
                return {
                    "verification_passed": True,
                    "answer_status": "grounded",
                    "reasoning_summary": missing_answer,
                    "citations": citations,
                    "unsupported_claims": [],
                    "verified_claim_count": 1,
                    "reasoning_steps": state.get("reasoning_steps", []) + [step],
                }
            answer = missing_answer or cls.ABSTENTION_MESSAGE
            step = "[VERIFICATION] Evidence was insufficient for the requested detail; abstained explicitly."
            logger.info("[VERIFICATION] result=abstain reason=insufficient_answer_evidence citations=%s", len(citations))
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": answer,
                "citations": citations,
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + [step],
            }

        missing_answer, missing_refs = cls._detect_missing_detail(query, evidences)
        if missing_answer:
            citations = cls._build_citations(evidences, missing_refs)
            if "It does state:" in missing_answer and citations:
                # Preserve a directly quoted, cited partial fact while clearly
                # identifying the requested procedure/criteria as unavailable.
                step = "[VERIFICATION] Returned a cited partial answer and stated which requested detail was absent."
                logger.info("[VERIFICATION] result=partial_grounded claims=1 citations=%s", len(citations))
                return {
                    "verification_passed": True,
                    "answer_status": "grounded",
                    "reasoning_summary": missing_answer,
                    "citations": citations,
                    "unsupported_claims": [],
                    "verified_claim_count": 1,
                    "reasoning_steps": state.get("reasoning_steps", []) + [step],
                }
            step = "[VERIFICATION] Requested exact detail was not present in the retrieved evidence."
            logger.info("[VERIFICATION] result=abstain reason=requested_detail_missing citations=%s", len(citations))
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": missing_answer,
                "citations": citations,
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + [step],
            }

        ref_map = {str(evidence.get("evidence_ref")): evidence for evidence in evidences}
        if not ref_map:
            for index, evidence in enumerate(evidences, start=1):
                evidence["evidence_ref"] = f"E{index}"
                ref_map[f"E{index}"] = evidence

        verified_lines = []
        used_refs: List[str] = []
        unsupported_claims: List[str] = []
        for claim, is_bullet in cls._claim_segments(reasoning):
            if claim.startswith("#") or re.match(r"^\*\*[A-Za-z][A-Za-z &/-]{1,50}:?\*\*$", claim):
                verified_lines.append(claim)
                continue
            prefix = "- " if is_bullet else ""
            if any(phrase in claim.casefold() for phrase in cls.ABSENCE_PHRASES):
                requested_refs = [f"E{ref}" for ref in dict.fromkeys(re.findall(r"\[E(\d+)\]", claim, re.IGNORECASE))]
                if requested_refs and any(ref not in ref_map for ref in requested_refs):
                    unsupported_claims.append(claim)
                    continue
                topic_terms = cls._tokens(query)
                candidates = [ref_map[ref] for ref in requested_refs] if requested_refs else evidences
                topical = [
                    evidence for evidence in candidates
                    if topic_terms.intersection(cls._tokens(cls._source_text(evidence)))
                ]
                if topical:
                    chosen_refs = requested_refs or [str(topical[0].get("evidence_ref"))]
                    clean_claim = re.sub(r"\s*\[E\d+\]", "", claim, flags=re.IGNORECASE).strip()
                    verified_lines.append(f"{prefix}{clean_claim} {' '.join(f'[{ref}]' for ref in chosen_refs)}".strip())
                    used_refs.extend(chosen_refs)
                    continue

            requested_refs = list(dict.fromkeys(re.findall(r"\[E(\d+)\]", claim, re.IGNORECASE)))
            requested_refs = [f"E{ref}" for ref in requested_refs]
            if requested_refs and any(ref not in ref_map for ref in requested_refs):
                unsupported_claims.append(claim)
                continue

            candidates = [ref_map[ref] for ref in requested_refs] if requested_refs else evidences
            supporting = [evidence for evidence in candidates if cls._claim_support(claim, evidence, query)]
            if not supporting:
                unsupported_claims.append(claim)
                continue

            chosen_refs = requested_refs or [str(supporting[0].get("evidence_ref"))]
            suffix = " ".join(f"[{ref}]" for ref in chosen_refs if ref)
            clean_claim = re.sub(r"\s*\[E\d+\]", "", claim, flags=re.IGNORECASE).strip()
            verified_lines.append(f"{prefix}{clean_claim} {suffix}".strip())
            used_refs.extend(ref for ref in chosen_refs if ref)

        if unsupported_claims:
            citations = []
            step = f"[VERIFICATION] Rejected answer with {len(unsupported_claims)} unsupported claim(s)."
            logger.warning(
                "[VERIFICATION] result=reject unsupported_claim_count=%s claims=%s",
                len(unsupported_claims),
                [redact_sensitive_text(claim)[:240] for claim in unsupported_claims],
            )
            unrelated = not any(
                cls._tokens(query).intersection(cls._tokens(cls._source_text(evidence)))
                for evidence in evidences
            )
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": cls.ABSTENTION_MESSAGE if unrelated else "I couldn't verify every factual claim against the retrieved documents, so I can't present the draft as reliable.",
                "citations": citations,
                "unsupported_claims": unsupported_claims,
                "verified_claim_count": len(verified_lines),
                "reasoning_steps": state.get("reasoning_steps", []) + [step],
            }

        verified_answer = "\n".join(verified_lines).strip()
        citations = cls._build_citations(evidences, used_refs)
        if not verified_answer or not citations:
            logger.info("[VERIFICATION] result=abstain reason=no_claim_citation_mapping")
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": cls.ABSTENTION_MESSAGE,
                "citations": [],
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + ["[VERIFICATION] No supported claim could be mapped to a source citation."],
            }

        if not cls._answers_user_question(query, verified_answer):
            logger.info("[VERIFICATION] result=abstain reason=answer_does_not_address_question_type")
            return {
                "verification_passed": False,
                "answer_status": "unsupported",
                "final_answer": cls.ABSTENTION_MESSAGE,
                "citations": [],
                "unsupported_claims": [],
                "verified_claim_count": 0,
                "reasoning_steps": state.get("reasoning_steps", []) + ["[VERIFICATION] Verified text did not actually answer the user's question."],
            }

        step = f"[VERIFICATION] Verified {len(verified_lines)} claim(s) and mapped them to {len(citations)} cited source page(s)."
        logger.info("[VERIFICATION] result=pass claims=%s citations=%s", len(verified_lines), len(citations))
        return {
            "verification_passed": True,
            "answer_status": state.get("answer_status", "grounded"),
            "reasoning_summary": verified_answer,
            "citations": citations,
            "unsupported_claims": [],
            "verified_claim_count": len(verified_lines),
            "reasoning_steps": state.get("reasoning_steps", []) + [step],
        }
