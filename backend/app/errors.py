from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def error_response(error: ApiError):
    return JSONResponse(status_code=error.status, content={"error": {"code": error.code, "message": error.message}},
                        headers={"WWW-Authenticate": "Bearer"} if error.status == 401 else None)
