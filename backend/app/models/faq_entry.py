class FaqEntryModel:
    """Data-access operations for the `faq_entries` MySQL table."""

    @staticmethod
    def list_public_approved_active(conn, event_id: int) -> list[dict]:
        """
        Retrieve ONLY approved and active FAQ entries belonging to `event_id`.
        Used for public event info starter questions and grounded AI retrieval.
        """
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, category, question, answer, keywords, display_order
                FROM faq_entries
                WHERE event_id = %s
                  AND is_approved = TRUE
                  AND is_active = TRUE
                ORDER BY display_order ASC, id ASC
                """,
                (event_id,),
            )
            return list(cursor.fetchall())

    @staticmethod
    def list_admin_faqs(
        conn,
        *,
        event_id: int | None = None,
        is_approved: bool | None = None,
        is_active: bool | None = None,
    ) -> list[dict]:
        clauses: list[str] = []
        params: list = []

        if event_id is not None:
            clauses.append('f.event_id = %s')
            params.append(event_id)
        if is_approved is not None:
            clauses.append('f.is_approved = %s')
            params.append(1 if is_approved else 0)
        if is_active is not None:
            clauses.append('f.is_active = %s')
            params.append(1 if is_active else 0)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT f.id,
                       f.event_id,
                       e.title AS event_title,
                       f.category,
                       f.question,
                       f.answer,
                       f.keywords,
                       f.is_approved,
                       f.is_active,
                       f.approved_by,
                       u.full_name AS approved_by_name,
                       f.display_order,
                       f.created_at,
                       f.updated_at
                FROM faq_entries f
                INNER JOIN events e ON e.id = f.event_id
                LEFT JOIN admin_users u ON u.id = f.approved_by
                {where_sql}
                ORDER BY f.event_id ASC, f.display_order ASC, f.id ASC
                """,
                tuple(params),
            )
            return list(cursor.fetchall())

    @staticmethod
    def get_by_id(conn, faq_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, event_id, category, question, answer, keywords,
                       is_approved, is_active, approved_by, display_order,
                       created_at, updated_at
                FROM faq_entries
                WHERE id = %s
                LIMIT 1
                """,
                (faq_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def create_faq(
        conn,
        *,
        event_id: int,
        category: str,
        question: str,
        answer: str,
        keywords: str | None,
        is_approved: bool,
        is_active: bool,
        approved_by: int | None,
        display_order: int,
    ) -> dict:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO faq_entries (
                    event_id, category, question, answer, keywords,
                    is_approved, is_active, approved_by, display_order
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event_id,
                    category,
                    question,
                    answer,
                    keywords,
                    1 if is_approved else 0,
                    1 if is_active else 0,
                    approved_by if is_approved else None,
                    display_order,
                ),
            )
            new_id = cursor.lastrowid
        return FaqEntryModel.get_by_id(conn, int(new_id))

    @staticmethod
    def update_faq(conn, faq_id: int, updates: dict) -> dict | None:
        if not updates:
            return FaqEntryModel.get_by_id(conn, faq_id)

        allowed_cols = (
            'category',
            'question',
            'answer',
            'keywords',
            'is_approved',
            'is_active',
            'approved_by',
            'display_order',
        )
        set_parts: list[str] = []
        params: list = []
        for col in allowed_cols:
            if col in updates:
                set_parts.append(f'{col} = %s')
                params.append(updates[col])

        if not set_parts:
            return FaqEntryModel.get_by_id(conn, faq_id)

        params.append(faq_id)
        with conn.cursor() as cursor:
            cursor.execute(
                f"UPDATE faq_entries SET {', '.join(set_parts)} WHERE id = %s",
                tuple(params),
            )
        return FaqEntryModel.get_by_id(conn, faq_id)
