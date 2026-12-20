import logging
import re
from urllib.parse import urlsplit

import httpx
import openai
from openai import OpenAI

from config import settings

for logger in ("openai", "httpx", "httpcore"):
    logging.getLogger(logger).setLevel(logging.WARNING)


def check_url(url: str) -> str:
    url = url.strip().rstrip("/")
    parsed = urlsplit(url)
    local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or "\\" in url
        or any(c.isspace() for c in url)
        or parsed.port == 0
        or (
            parsed.scheme != "https"
            and not (settings.DEV and local and parsed.scheme == "http")
        )
        or (not settings.DEV and url not in settings.ALLOWED)
    ):
        raise ValueError("Base URL không hợp lệ hoặc chưa được cho phép.")
    return url


class AIClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: int,
    ):
        url = check_url(base_url)
        if not api_key:
            raise ValueError(
                "Nhập API Key trong Cài đặt. Với Ollama có thể dùng 'ollama'."
            )
        if len(api_key) >= 8 and (api_key in url or api_key in model):
            raise ValueError("Không đặt khóa trong địa chỉ hoặc tên model.")
        self.model, self.temperature, self.max_tokens = (
            model.strip(),
            temperature,
            max_tokens,
        )
        self._secret = api_key
        self.tokens = None
        self.on_response = None
        self.sdk = OpenAI(
            api_key=api_key,
            base_url=url,
            timeout=timeout,
            max_retries=0,
            http_client=httpx.Client(
                follow_redirects=False, trust_env=False, timeout=timeout
            ),
        )

    def close(self) -> None:
        """Release the SDK connection pool at the end of a desktop task."""
        self.sdk.close()

    def _call(self, fn):
        try:
            return fn()
        except openai.APITimeoutError:
            message = "Hết thời gian chờ. Tăng Request Timeout."
        except openai.APIConnectionError:
            message = "Không kết nối được. Kiểm tra mạng và Base URL."
        except openai.APIStatusError as exc:
            message = {
                401: "API Key không hợp lệ.",
                403: "Không có quyền truy cập.",
                402: "Hết hạn mức.",
                404: "Kiểm tra Base URL, model hoặc hỗ trợ endpoint.",
                429: "Quá nhiều yêu cầu hoặc hết quota.",
                400: "Kiểm tra Model Name và tham số sinh.",
            }.get(exc.status_code, "Dịch vụ AI lỗi.")
        except (
            openai.OpenAIError,
            httpx.HTTPError,
            RuntimeError,
            LookupError,
            TypeError,
            AttributeError,
            ValueError,
        ):
            message = "Phản hồi API không tương thích. Kiểm tra cấu hình."
        raise ValueError(message)

    def models(self) -> list[str]:
        return [
            m
            for m in self._call(lambda: [m.id for m in self.sdk.models.list().data])
            if self._secret not in m
        ]

    def chat(self, system: str, content: str, probe=False) -> str:
        if not self.model:
            raise ValueError("Nhập Model Name.")
        payload = system + "\n" + content
        if (len(self._secret) >= 8 and self._secret in payload) or re.search(
            r"""(?i)(?:\bsk-[a-z0-9_-]{18,}|bearer\s+[\w.-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:password|api[_ -]?key)["\x27]?\s*[:=]\s*["\x27]?[^\s,"\x27]{8,})""",
            payload,
        ):
            raise ValueError(
                "Có dấu hiệu thông tin xác thực trong dữ liệu. Hãy ẩn dữ liệu nhạy cảm trước khi gửi."
            )
        params = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
        }
        if not probe:
            params.update(temperature=self.temperature, max_tokens=self.max_tokens)
            params["messages"].insert(0, {"role": "system", "content": system})
        if self.model in settings.NO_THINKING_MODELS and not probe:
            params["extra_body"] = {"thinking": {"type": "disabled"}}

        def completion():
            response = self.sdk.chat.completions.create(**params)
            if self.on_response is not None:
                self.on_response(response.model_dump(mode="json"))
            count = getattr(getattr(response, "usage", None), "total_tokens", None)
            if isinstance(count, int):
                self.tokens = (self.tokens or 0) + count
            return response.choices[0].message.content

        if hasattr(self, "checkpoint"):
            self.checkpoint("Gửi yêu cầu AI")
        answer = self._call(completion)
        if hasattr(self, "checkpoint"):
            self.checkpoint("Đã nhận phản hồi")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Model trả về nội dung trống.")
        return (
            answer.replace(self._secret, "[REDACTED]")
            if isinstance(self._secret, str) and len(self._secret) >= 8
            else answer
        )
