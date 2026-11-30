"""Automated validation package (ticket 10, contract `av/3-scoped`).

``listener`` is the listening/2 state machine and ``methods`` the shuffle/2
generators. Both are pure: they take a logical clock, never touch files or
sockets and never call a system clock. The prototype's v1 engine stays a
separate historical reader.
"""
