"""Kịch bản kiểm thử tải Locust cho EnglishHub (NFR1: 200 người dùng đồng thời).

Chạy headless:
    locust -f scripts/locustfile.py --headless -u 200 -r 40 -t 30s --host http://127.0.0.1:8010
"""
from __future__ import annotations

import random

from locust import HttpUser, between, task

DEMO_STUDENTS = [
    "an.nm@truong.edu.vn",
    "huy.td@truong.edu.vn",
    "trang.lt@truong.edu.vn",
    "bao.pq@truong.edu.vn",
    "linh.hk@truong.edu.vn",
    "nam.vn@truong.edu.vn",
    "mai.dt@truong.edu.vn",
    "han.bg@truong.edu.vn",
]
DEMO_PASSWORD = "matkhau123"
CSRF_HDR = {"X-Requested-With": "fetch"}


class StudentUser(HttpUser):
    wait_time = between(0.5, 1.5)

    def on_start(self) -> None:
        self.lesson_ids: list[int] = []
        self.questions_by_lesson: dict[int, list[int]] = {}
        email = random.choice(DEMO_STUDENTS)
        with self.client.post(
            "/api/auth/login",
            json={"email": email, "password": DEMO_PASSWORD},
            headers=CSRF_HDR,
            name="/api/auth/login",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"Login failed: {resp.status_code} {resp.text[:120]}")
                return

        # Nạp danh sách bài học khối lớp của học sinh
        r = self.client.get("/api/units", name="/api/units")
        if r.status_code == 200:
            data = r.json()
            for u in data.get("units", []):
                for ls in u.get("lessons", []):
                    self.lesson_ids.append(ls["id"])

    @task(4)
    def view_dashboard(self) -> None:
        self.client.get("/api/dashboard", name="/api/dashboard")

    @task(3)
    def view_units(self) -> None:
        r = self.client.get("/api/units", name="/api/units")
        if r.status_code == 200 and not self.lesson_ids:
            for u in r.json().get("units", []):
                for ls in u.get("lessons", []):
                    self.lesson_ids.append(ls["id"])

    @task(3)
    def view_lesson(self) -> None:
        if not self.lesson_ids:
            return
        lid = random.choice(self.lesson_ids)
        self.client.get(f"/api/lessons/{lid}", name="/api/lessons/{id}")

    @task(2)
    def load_practice(self) -> None:
        if not self.lesson_ids:
            return
        lid = random.choice(self.lesson_ids)
        r = self.client.get(f"/api/practice/{lid}", name="/api/practice/{id}")
        if r.status_code == 200:
            qs = r.json().get("questions", [])
            if qs:
                self.questions_by_lesson[lid] = [q["id"] for q in qs]

    @task(1)
    def submit_practice(self) -> None:
        if not self.lesson_ids:
            return
        lid = random.choice(self.lesson_ids)
        qids = self.questions_by_lesson.get(lid)
        if not qids:
            r = self.client.get(f"/api/practice/{lid}", name="/api/practice/{id}")
            if r.status_code != 200:
                return
            qids = [q["id"] for q in r.json().get("questions", [])]
            if not qids:
                return
            self.questions_by_lesson[lid] = qids

        answers = {str(qid): random.choice(("A", "B", "C", "D")) for qid in qids}
        with self.client.post(
            f"/api/practice/{lid}/submit",
            json={"answers": answers},
            headers=CSRF_HDR,
            name="/api/practice/{id}/submit",
            catch_response=True,
        ) as resp:
            # 200 = chấm thành công; 409 = hết lượt theo quy tắc BR7 (hành vi nghiệp vụ hợp lệ)
            if resp.status_code in (200, 409):
                resp.success()
            else:
                resp.failure(f"Submit failed: {resp.status_code} {resp.text[:120]}")