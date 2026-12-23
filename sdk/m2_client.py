import httpx


class M2Client:
    def __init__(self, base_url: str, service_token: str, timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.service_token = service_token
        self.timeout = timeout

    def submit(self, request: dict, correlation_id: str | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.service_token}",
            "Content-Type": "application/json",
        }
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(
                f"{self.base_url}/v1/requests",
                json=request,
                headers=headers,
            )
            response.raise_for_status()
            return response.json()
