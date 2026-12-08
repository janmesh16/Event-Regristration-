import json


class RequirementAnalysisModel:
    """Persistence operations for `requirement_analyses` MySQL table."""

    @staticmethod
    def create_analysis(
        conn,
        *,
        event_id: int,
        attendee_id: int | None,
        source_type: str,
        source_reference: str | None,
        raw_text: str,
        primary_intent: str,
        secondary_intents: list[str],
        classification_status: str,
        extracted_requirements: list[dict],
        clarification_needed: bool,
        human_review_recommended: bool,
        analysis_status: str,
        error_code: str | None = None,
    ) -> dict:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO requirement_analyses (
                    event_id,
                    attendee_id,
                    source_type,
                    source_reference,
                    raw_text,
                    primary_intent,
                    secondary_intents,
                    classification_status,
                    extracted_requirements,
                    clarification_needed,
                    human_review_recommended,
                    analysis_status,
                    error_code
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event_id,
                    attendee_id,
                    source_type,
                    source_reference,
                    raw_text,
                    primary_intent,
                    json.dumps(secondary_intents),
                    classification_status,
                    json.dumps(extracted_requirements),
                    1 if clarification_needed else 0,
                    1 if human_review_recommended else 0,
                    analysis_status,
                    error_code,
                ),
            )
            new_id = int(cursor.lastrowid)

        return RequirementAnalysisModel.get_by_id(conn, new_id)

    @staticmethod
    def update_analysis(
        conn,
        analysis_id: int,
        *,
        primary_intent: str,
        classification_status: str,
        extracted_requirements: list[dict],
        clarification_needed: bool,
        human_review_recommended: bool,
        analysis_status: str,
        error_code: str | None = None,
    ) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE requirement_analyses
                SET primary_intent = %s,
                    classification_status = %s,
                    extracted_requirements = %s,
                    clarification_needed = %s,
                    human_review_recommended = %s,
                    analysis_status = %s,
                    error_code = %s
                WHERE id = %s
                """,
                (
                    primary_intent,
                    classification_status,
                    json.dumps(extracted_requirements),
                    1 if clarification_needed else 0,
                    1 if human_review_recommended else 0,
                    analysis_status,
                    error_code,
                    analysis_id,
                ),
            )
        return RequirementAnalysisModel.get_by_id(conn, analysis_id)

    @staticmethod
    def get_by_id(conn, analysis_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, event_id, attendee_id, source_type, source_reference,
                       raw_text, primary_intent, secondary_intents, classification_status,
                       extracted_requirements, clarification_needed, human_review_recommended,
                       analysis_status, error_code, created_at, updated_at
                FROM requirement_analyses
                WHERE id = %s
                LIMIT 1
                """,
                (analysis_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_analyses(
        conn,
        *,
        event_id: int | None = None,
        analysis_status: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        clauses: list[str] = []
        params: list = []

        if event_id is not None:
            clauses.append('ra.event_id = %s')
            params.append(event_id)
        if analysis_status is not None:
            clauses.append('ra.analysis_status = %s')
            params.append(analysis_status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ''
        params.append(int(limit))

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT ra.id,
                       ra.event_id,
                       e.title AS event_title,
                       ra.attendee_id,
                       ra.source_type,
                       ra.source_reference,
                       ra.raw_text,
                       ra.primary_intent,
                       ra.secondary_intents,
                       ra.classification_status,
                       ra.extracted_requirements,
                       ra.clarification_needed,
                       ra.human_review_recommended,
                       ra.analysis_status,
                       ra.error_code,
                       ra.created_at
                FROM requirement_analyses ra
                INNER JOIN events e ON e.id = ra.event_id
                {where_sql}
                ORDER BY ra.created_at DESC, ra.id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            return list(cursor.fetchall())
