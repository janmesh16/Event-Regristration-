class AssistantTurnModel:
    """Bounded, session-isolated conversation turn storage in `assistant_turns`."""

    @staticmethod
    def get_recent_turns(
        conn, *, event_id: int, session_token_hash: str, limit: int = 4
    ) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT role, content, created_at
                FROM assistant_turns
                WHERE event_id = %s AND session_token_hash = %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (event_id, session_token_hash, int(limit)),
            )
            rows = list(cursor.fetchall())
        rows.reverse()
        return rows

    @staticmethod
    def append_turn_pair(
        conn,
        *,
        event_id: int,
        session_token_hash: str,
        user_message: str,
        assistant_answer: str,
    ) -> None:
        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO assistant_turns (event_id, session_token_hash, role, content)
                VALUES (%s, %s, %s, %s)
                """,
                [
                    (event_id, session_token_hash, 'user', user_message),
                    (event_id, session_token_hash, 'assistant', assistant_answer),
                ],
            )
