import os
import uuid

from locust import HttpUser, task, between, events
from locust.exception import StopUser


class URLShortenerUser(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        email = os.getenv("LOADTEST_EMAIL")
        password = os.getenv("LOADTEST_PASSWORD")

        if not email or not password:
            raise StopUser()

        with self.client.post(
            "/auth/login",
            data={"username": email, "password": password},
            name="/auth/login",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"Login failed: HTTP {response.status_code}")
                raise StopUser()

            try:
                token = response.json().get("access_token")
            except ValueError:
                response.failure("Login returned invalid JSON")
                raise StopUser()

            if not token:
                response.failure("Login response missing access_token")
                raise StopUser()

            response.success()

        self.client.headers.update({
            "Authorization": f"Bearer {token}"
        })

        self.short_codes = []
        self.created_count = 0

    @task(1)
    def create_short_url(self):
        if self.created_count >= 3:
            return

        test_url = f"https://example.com/?loadtest={uuid.uuid4().hex}"

        with self.client.post(
            "/shorten",
            json={"long_url": test_url},
            name="/shorten",
            catch_response=True,
        ) as response:
            if response.status_code not in (200, 201):
                response.failure(f"Shortening failed: HTTP {response.status_code}")
                return

            try:
                data = response.json()
                short_code = data.get("short_code")
            except ValueError:
                response.failure("Invalid shortening response")
                return

            if not short_code:
                response.failure("Response missing short_code")
                return

            self.short_codes.append(short_code)
            self.created_count += 1
            response.success()

    @task(5)
    def open_short_url(self):
        if not self.short_codes:
            return

        short_code = self.short_codes[-1]

        with self.client.get(
            f"/{short_code}",
            name="/{short_code}",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if response.status_code == 307 and response.headers.get("Location"):
                response.success()
            else:
                response.failure(
                    f"Redirect failed: HTTP {response.status_code}"
                )

    @task(2)
    def get_link_history(self):
        with self.client.get(
            "/links",
            name="/links",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"History failed: HTTP {response.status_code}")
                return

            try:
                data = response.json()
                if not isinstance(data.get("links"), list):
                    response.failure("Invalid history response")
                    return
            except (ValueError, AttributeError):
                response.failure("Invalid history JSON")
                return

            response.success()
