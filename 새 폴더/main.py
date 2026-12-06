import os
import secrets

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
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

@app.get("/", include_in_schema=False)
def study_page():
    return HTMLResponse("""<!doctype html>
<html lang="ko">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>유튜브 학습</title>
<style>
* { box-sizing: border-box }
body { margin: 0; padding: 32px 18px; background: #f5f6fa; color: #20263a; font: 16px/1.6 system-ui, sans-serif }
main { max-width: 680px; margin: auto; padding: clamp(20px, 5vw, 36px); background: white; border: 1px solid #dce0eb; border-radius: 20px }
h1 { margin-top: 0 }
label { display: block; font-weight: 650; margin: 16px 0 4px }
input, textarea, button { font: inherit }
input, textarea { width: 100%; padding: 10px 12px; border: 1px solid #aeb7cc; border-radius: 8px }
textarea { resize: vertical }
button { margin-top: 16px; padding: 10px 18px; border: 0; border-radius: 8px; background: #3d46a8; color: white; cursor: pointer }
button:disabled { opacity: .65; cursor: wait }
#answer { white-space: pre-wrap; overflow-wrap: anywhere; border-top: 1px solid #dce0eb; padding-top: 16px }
</style>
<main>
<h1>유튜브 학습</h1>
<form id="study">
  <label for="video">공개 유튜브 링크</label>
  <input id="video" type="url" placeholder="https://www.youtube.com/watch?v=…" required>
  <label for="question">질문</label>
  <textarea id="question" rows="3" placeholder="비워두면 핵심 내용과 시간대를 요약해요."></textarea>
  <label for="key">접속 키 (Render의 ACTION_API_KEY)</label>
  <input id="key" type="password" autocomplete="off" required>
  <button type="submit">영상 분석</button>
</form>
<p id="status" role="status"></p>
<section id="answer" aria-label="분석 결과" aria-live="polite" hidden></section>
</main>
<script>
const form = document.querySelector("#study");
const button = form.querySelector("button");
const status = document.querySelector("#status");
const answer = document.querySelector("#answer");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const key = document.querySelector("#key").value.trim();
  answer.hidden = true;
  answer.textContent = "";
  if (!/^[!-~]+$/.test(key)) {
    status.textContent = "Render에서 접속 키의 값만 복사해 주세요.";
    return;
  }

  button.disabled = true;
  status.textContent = "영상을 분석하고 있어요. 잠시 기다려 주세요.";
  try {
    const response = await fetch("/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + key },
      body: JSON.stringify({
        youtube_url: document.querySelector("#video").value.trim(),
        question: document.querySelector("#question").value.trim()
          || "핵심 내용을 요약하고 관련 시간대를 알려줘."
      }),
      signal: AbortSignal.timeout(180000)
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      status.textContent = typeof result.detail === "string"
        ? result.detail : "서버 요청에 실패했어요 (" + response.status + ").";
      return;
    }
    status.textContent = "";
    answer.textContent = result.answer;
    answer.hidden = false;
  } catch (error) {
    status.textContent = error.name === "TimeoutError"
      ? "서버 응답 시간이 초과됐어요. 짧은 공개 영상으로 다시 시도해 주세요."
      : "서버에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요.";
  } finally {
    button.disabled = false;
  }
});
</script>
</html>""")
