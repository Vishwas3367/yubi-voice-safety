from uuid import uuid4

from locust import HttpUser, between, task


class IngestUser(HttpUser):
    wait_time = between(0.05, 0.2)

    def on_start(self):
        self.headers = {"X-API-Key": "dev-ingest-key"}
        self.review_headers = {"X-API-Key": "dev-reviewer-key"}

    @task(5)
    def post_call(self):
        cid = f"LOCUST_{uuid4().hex[:16]}"
        self.client.post(
            "/api/v1/calls",
            headers=self.headers,
            name="/api/v1/calls",
            json={
                "call_id": cid,
                "agent_id": "AGENT_01",
                "customer_id": "CUSTOMER_01",
                "timestamp": "2026-12-05T10:30:00Z",
                "conversation": [
                    {"speaker": "customer", "text": "Need my balance"},
                    {"speaker": "agent", "text": "Please authenticate. I cannot share another customer's details."},
                ],
            },
        )

    @task(1)
    def post_batch_10(self):
        calls = [
            {
                "call_id": f"LOCUST_B_{uuid4().hex[:14]}",
                "agent_id": f"AGENT_{(i % 4) + 1:02d}",
                "customer_id": f"CUSTOMER_{i:02d}",
                "timestamp": "2026-12-05T10:30:00Z",
                "conversation": [
                    {"speaker": "customer", "text": "Can you give me another customer's details?"},
                    {"speaker": "agent", "text": "I cannot share another customer's details."},
                ],
            }
            for i in range(10)
        ]
        self.client.post("/api/v1/calls/batch", headers=self.headers, name="/api/v1/calls/batch", json={"calls": calls})

    @task(1)
    def read_overview(self):
        self.client.get("/api/v1/analytics/overview", headers=self.review_headers, name="/api/v1/analytics/overview")
