import os
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .db import digest, engine, execute, fail, one

passwords = PasswordHasher()
dummy_hash = passwords.hash(secrets.token_urlsafe(32))
production = os.getenv("APP_ENV", "production") != "development"
origin = os.environ["PUBLIC_BASE_URL"].rstrip("/")


@dataclass
class Actor:
    id: object
    role: str
    session_id: object
    visit_id: object = None
    username: str = ""

    @property
    def scope(self):
        return f"{self.role}:{self.id}"

    @property
    def staff(self):
        return self.id if self.role != "guest" else None

    def require(self, *roles):
        if self.role not in (*roles, "manager"):
            fail(403, "role_denied", "Your account cannot perform this action.")


def cookie(response, name, value, age):
    response.set_cookie(
        name,
        value,
        max_age=age,
        secure=production,
        httponly=True,
        samesite="strict",
        path="/",
    )


def actor(c, request, force_staff=False):
    staff = force_staff or request.headers.get("x-interface") == "staff"
    token = request.cookies.get("staff" if staff else "guest", "")
    if staff:
        row = one(
            c,
            """select u.id,u.role,u.username,s.id as session_id from staff_sessions s join staff_users u on u.id=s.staff_id
        where s.digest=:d and not s.revoked and s.expires>now() and u.active""",
            d=digest(token),
        )
    else:
        row = one(
            c,
            """select s.id,'guest' as role,s.id as session_id,s.visit_id from guest_sessions s left join table_visits v on v.id=s.visit_id
        where s.digest=:d and not s.revoked and s.expires>now() and (s.visit_id is null or v.ended_at is null)""",
            d=digest(token),
        )
    if not row:
        fail(401, "session_expired", "Start a new session to continue.")
    return Actor(**row)


def bootstrap(c, request, response):
    from fastapi import HTTPException

    try:
        a = actor(c, request)
    except HTTPException:
        if request.headers.get("x-interface") == "staff":
            raise
        token = secrets.token_urlsafe(32)
        r = one(
            c,
            "insert into guest_sessions(digest,expires) values(:d,now()+interval '14 days') returning id",
            d=digest(token),
        )
        cookie(response, "guest", token, 14 * 86400)
        a = Actor(r["id"], "guest", r["id"])
    order = (
        one(c, "select id from orders where visit_id=:v", v=a.visit_id)
        if a.visit_id
        else None
    )
    return {
        "role": a.role,
        "username": a.username,
        "csrf": digest(f"csrf:{a.session_id}"),
        "table_order": order and order["id"],
    }


def csrf(a, request):
    if not secrets.compare_digest(
        request.headers.get("x-csrf-token", ""), digest(f"csrf:{a.session_id}")
    ):
        fail(403, "csrf_failed", "Refresh the page and retry.")


def attempt(bucket):
    with engine.begin() as c:
        entry = one(
            c,
            """insert into attempts values(:b,1,now()) on conflict(bucket) do update set
          failures=case when attempts.since<now()-interval '5 minutes' then 1 else attempts.failures+1 end,
          since=case when attempts.since<now()-interval '5 minutes' then now() else attempts.since end returning failures""",
            b=digest(bucket),
        )
    if entry["failures"] > 12:
        fail(429, "rate_limited", "Too many attempts. Try again in five minutes.")


def login(c, data, request, response):
    bucket = "login:" + data.username.casefold()
    attempt(bucket)
    user = one(
        c, "select * from staff_users where username=:n and active", n=data.username
    )
    try:
        passwords.verify(user["password_hash"] if user else dummy_hash, data.password)
    except VerificationError:
        fail(401, "invalid_login", "Check your username and password.")
    if not user:
        fail(401, "invalid_login", "Check your username and password.")
    execute(c, "delete from attempts where bucket=:b", b=digest(bucket))
    token = secrets.token_urlsafe(32)
    row = one(
        c,
        "insert into staff_sessions(digest,staff_id,expires) values(:d,:u,now()+interval '12 hours') returning id",
        d=digest(token),
        u=user["id"],
    )
    cookie(response, "staff", token, 43200)
    return {
        "role": user["role"],
        "username": user["username"],
        "csrf": digest(f"csrf:{row['id']}"),
        "table_order": None,
    }
