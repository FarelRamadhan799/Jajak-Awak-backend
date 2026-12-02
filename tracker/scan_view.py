import base64
import json
import os
import time
import traceback
import httpx
from google import genai
from google.genai import types, errors as genai_errors
from pydantic import BaseModel
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import status

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MODEL_PRIMARY = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MODEL_FALLBACK = os.getenv("GEMINI_MODEL_FALLBACK", "")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
AI_PRIMARY_PROVIDER = os.getenv("AI_PRIMARY_PROVIDER", "gemini").strip().lower()

# Paksa transport IPv4 (0.0.0.0) agar tidak terkena delay timeout IPv6 di Windows
API_KEY = os.getenv("GEMINI_API_KEY")
GENAI_CLIENT = (
    genai.Client(
        api_key=API_KEY,
        http_options=types.HttpOptions(
            client_args={"transport": httpx.HTTPTransport(local_address="0.0.0.0")}
        ),
    )
    if API_KEY
    else None
)

HAS_AI_PROVIDER = bool(GENAI_CLIENT or GROQ_API_KEY)


class AIServiceBusyError(Exception):
    """Muncul saat provider AI sedang sibuk atau terkena limit 429."""


def generate_with_retry(contents, config, retries=2):
    models = [MODEL_PRIMARY] + ([MODEL_FALLBACK] if MODEL_FALLBACK else [])
    last_error = None

    for model_name in models:
        for attempt in range(retries):
            try:
                return GENAI_CLIENT.models.generate_content(
                    model=model_name, contents=contents, config=config
                )
            except genai_errors.ServerError as e:
                last_error = e
                print(f"[GEMINI RETRY] Model {model_name} attempt {attempt + 1} gagal: {e}")
                time.sleep(1.0 * (attempt + 1))
            except genai_errors.ClientError as e:
                if getattr(e, "code", None) == 429:
                    raise AIServiceBusyError(str(e)) from e
                raise
    raise AIServiceBusyError(str(last_error))


def _call_gemini(prompt: str, schema_model: type[BaseModel], image_bytes: bytes | None = None, mime_type: str = "image/jpeg"):
    contents = [prompt]
    if image_bytes:
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        contents = [image_part, prompt]

    response = generate_with_retry(
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema_model,
            temperature=0.2,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    return schema_model.model_validate_json(response.text)


def _call_groq(prompt: str, schema_model: type[BaseModel], image_bytes: bytes | None = None, mime_type: str = "image/jpeg", retries: int = 2):
    schema_json = json.dumps(schema_model.model_json_schema(), ensure_ascii=False)
    full_prompt = (
        f"{prompt}\n\n"
        f"Balas HANYA dalam format JSON valid yang sesuai persis dengan skema berikut:\n{schema_json}"
    )

    if image_bytes:
        b64_img = base64.b64encode(image_bytes).decode("utf-8")
        model_name = GROQ_VISION_MODEL
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": full_prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64_img}"}},
                ],
            }
        ]
    else:
        model_name = GROQ_TEXT_MODEL
        messages = [{"role": "user", "content": full_prompt}]

    payload = {
        "model": model_name,
        "messages": messages,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    last_error = None
    transport = httpx.HTTPTransport(local_address="0.0.0.0")
    with httpx.Client(transport=transport, timeout=30.0) as client:
        for attempt in range(retries):
            try:
                resp = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers=headers,
                    json=payload,
                )
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = AIServiceBusyError(f"Groq HTTP {resp.status_code}: {resp.text[:200]}")
                    print(f"[GROQ RETRY] Model {model_name} attempt {attempt + 1} gagal: {resp.status_code}")
                    time.sleep(1.0 * (attempt + 1))
                    continue

                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                return schema_model.model_validate_json(content)
            except httpx.RequestError as e:
                last_error = AIServiceBusyError(str(e))
                time.sleep(1.0 * (attempt + 1))

    raise last_error or AIServiceBusyError("Groq gagal merespons.")


def generate_structured_json(prompt: str, schema_model: type[BaseModel], image_bytes: bytes | None = None, mime_type: str = "image/jpeg"):
    order = ["groq", "gemini"] if AI_PRIMARY_PROVIDER == "groq" else ["gemini", "groq"]
    providers = [
        p for p in order
        if (p == "gemini" and GENAI_CLIENT) or (p == "groq" and GROQ_API_KEY)
    ]

    last_error = None
    for idx, provider in enumerate(providers):
        try:
            if provider == "gemini":
                return _call_gemini(prompt, schema_model, image_bytes, mime_type)
            return _call_groq(prompt, schema_model, image_bytes, mime_type)
        except Exception as e:
            last_error = e
            has_next = idx < len(providers) - 1
            if has_next:
                print(f"[AI FALLBACK] Provider {provider} gagal ({e}), beralih ke {providers[idx + 1]}...")
                continue
            raise
    raise last_error


class ScanResult(BaseModel):
    is_food: bool
    dish_name: str
    serving_size_grams: float
    calories: float
    protein: float
    carbs: float
    fat: float


PROMPT = """
Ahli gizi Indonesia (acuan TKPI/USDA).
1. Jika ada label gizi, gunakan nilai pada label sesuai takaran sajinya.
2. Jika tidak ada label, identifikasi makanan terlihat, perkirakan total berat (gram) untuk seluruh porsi di foto (bukan per 100g), lalu hitung total kalori, protein, karbohidrat, dan lemak (perhitungkan minyak jika digoreng/ditumis).
3. Nama dalam bahasa Indonesia. Jika bukan makanan, set is_food = false.
"""


class FoodScanView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'scan'

    def post(self, request):
        t0 = time.perf_counter()
        if not HAS_AI_PROVIDER:
            return Response({"error": "Layanan scan belum dikonfigurasi."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        image_file = request.FILES.get('image')
        if not image_file:
            return Response({"error": "Tidak ada gambar yang diunggah."}, status=status.HTTP_400_BAD_REQUEST)
        if image_file.size > MAX_IMAGE_BYTES:
            return Response({"error": "Ukuran gambar maksimal 8 MB."}, status=status.HTTP_400_BAD_REQUEST)

        raw_bytes = image_file.read()
        mime_type = image_file.content_type or "image/jpeg"
        t1 = time.perf_counter()

        hint = (request.data.get('hint') or '').strip()[:200]
        prompt = f"{PROMPT}\nCatatan user: {hint}" if hint else PROMPT

        try:
            result = generate_structured_json(
                prompt=prompt,
                schema_model=ScanResult,
                image_bytes=raw_bytes,
                mime_type=mime_type,
            )
            t2 = time.perf_counter()
            print(
                f"[SCAN TIMING] Primary: {AI_PRIMARY_PROVIDER} | Size: {len(raw_bytes) // 1024}KB | "
                f"Prep: {t1 - t0:.2f}s | AI: {t2 - t1:.2f}s | Total: {t2 - t0:.2f}s"
            )

            if not result.is_food or result.serving_size_grams <= 0:
                return Response(
                    {"error": "Makanan tidak terdeteksi pada gambar."},
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            return Response({
                "product_name": result.dish_name.strip()[:255] or "Makanan",
                "serving_size_grams": round(max(result.serving_size_grams, 1), 1),
                "calories": round(max(result.calories, 0), 1),
                "protein": round(max(result.protein, 0), 1),
                "carbs": round(max(result.carbs, 0), 1),
                "fat": round(max(result.fat, 0), 1),
            })

        except AIServiceBusyError:
            traceback.print_exc()
            return Response(
                {"error": "Layanan AI sedang sibuk. Coba lagi beberapa saat."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            traceback.print_exc()
            return Response(
                {"error": "Gagal menganalisis gambar. Coba lagi nanti."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )