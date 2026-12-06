import os
import secrets

from fastapi import FastAPI, Header, HTTPException
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, HttpUrl

app = FastAPI(
    title="YouTube Study",
    version="1.0.0",
    servers=[{"url": os.environ["PUBLIC_BASE_URL"].rstrip("/")}],
)


class VideoQuestion(BaseModel):
    youtube_url: HttpUrl
    question: str


@app.post("/analyze", operation_id="analyzeYouTubeVideo")
def analyze_video(
    request: VideoQuestion,
    authorization: str = Header(default="", include_in_schema=False),
):
    expected = f"Bearer {os.environ['ACTION_API_KEY']}"
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="인증 키를 확인하세요.")

    if request.youtube_url.host not in {
        "www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"
    }:
        raise HTTPException(status_code=400, detail="유튜브 링크를 입력하세요.")

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    try:
        response = client.models.generate_content(
            model=os.environ["GEMINI_MODEL"],
            contents=[
                types.Part(
                    file_data=types.FileData(file_uri=str(request.youtube_url))
                ),
                types.Part.from_text(
                    text=(
                        "영상에 근거해 한국어로 답하세요. "
                        "확인할 수 있는 근거 장면의 시간대(MM:SS)를 표시하세요. "
                        "근거가 부족하면 그 점을 말하세요.\n\n"
                        f"질문: {request.question}"
                    )
                ),
            ],
        )
    except errors.APIError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Gemini 요청 실패 ({exc.code}). 모델과 공개 영상 링크를 확인하세요.",
        ) from exc

    if not response.text:
        raise HTTPException(status_code=502, detail="Gemini가 답변을 반환하지 않았어요.")
    return {"answer": response.text}