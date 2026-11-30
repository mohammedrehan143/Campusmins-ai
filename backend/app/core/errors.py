from fastapi import HTTPException, status

class CampusMindException(HTTPException):
    def __init__(self, detail: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail=detail)

class DocumentProcessingError(CampusMindException):
    def __init__(self, detail: str):
        super().__init__(detail=f"Document processing failed: {detail}", status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)

class DocumentNotFoundError(CampusMindException):
    def __init__(self, document_id: str):
        super().__init__(detail=f"Document with id {document_id} was not found", status_code=status.HTTP_404_NOT_FOUND)

class UnauthorizedAccessError(CampusMindException):
    def __init__(self, detail: str = "Access denied: insufficient permissions"):
        super().__init__(detail=detail, status_code=status.HTTP_403_FORBIDDEN)

class RetrievalError(CampusMindException):
    def __init__(self, detail: str):
        super().__init__(detail=f"Retrieval error: {detail}", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
