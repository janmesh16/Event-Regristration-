# Setup and Execution Guide (Fresh Installation)

---

## 1. Prerequisites
- macOS / Linux / Windows (WSL2)
- **Python 3.12+** (tested on `3.14.3`)
- **Node.js 18+** & **npm**
- **MySQL 8.x Server** running on `127.0.0.1:3306`

## 2. Repository & Python Virtual Environment Setup
```bash
git clone <repository-url>
cd event-registration-assistant
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
```

## 3. Frontend Dependencies
```bash
npm --prefix frontend install
```

## 4. MySQL Database Creation, Migration & Seed Data
```bash
mysql -u root -e "CREATE DATABASE IF NOT EXISTS event_registration_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -e "CREATE DATABASE IF NOT EXISTS event_registration_test_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

mysql -u root event_registration_db < database/schema.sql
mysql -u root event_registration_db < database/seed_data.sql
mysql -u root event_registration_test_db < database/schema.sql
```
*(Optional least-privilege MySQL user: grant `SELECT, INSERT, UPDATE` on `event_registration_db.*` and `SELECT, INSERT, UPDATE, DELETE` on `event_registration_test_db.*` to `event_reg_app`.)*

## 5. Environment Files (Never Commit `.env`)
1. `cp backend/.env.example backend/.env` — fill `MYSQL_USER`, `MYSQL_PASSWORD`, keep `FLASK_PORT=5001`.
2. `cp frontend/.env.example frontend/.env` — verify `VITE_API_BASE_URL=http://127.0.0.1:5001`.
3. **LLM Provider Setup (Optional for Live AI):** Set `AI_PROVIDER=gemini` (or `openai`), `AI_MODEL_NAME=gemini-2.5-flash`, and `AI_API_KEY=<your_key>` in `backend/.env`.
4. **Email Provider Setup (Optional Live SMTP / Mailpit):** Set `MAIL_PROVIDER=smtp`, `MAIL_HOST=127.0.0.1`, `MAIL_PORT=1025`, `MAIL_USE_TLS=false` for local **Mailpit**, or `MAIL_PROVIDER=test_adapter` for safe local adapter testing.

## 6. Initialize First Administrator Account
```bash
cd backend
ADMIN_BOOTSTRAP_EMAIL=coordinator@example.com \
ADMIN_BOOTSTRAP_USERNAME=coordinator \
ADMIN_BOOTSTRAP_FULL_NAME="Lead Coordinator" \
ADMIN_BOOTSTRAP_PASSWORD="ChangeMeStrong#2026" \
.venv/bin/python scripts/bootstrap_admin.py
```

## 7. Start Backend & Frontend
- **Backend (`127.0.0.1:5001`):**
  ```bash
  backend/.venv/bin/python backend/run.py
  ```
- **Frontend (`http://localhost:5173`):**
  ```bash
  npm --prefix frontend run dev
  ```

## 8. Access URLs
- **Attendee Registration & FAQ Chatbot:** `http://localhost:5173/`
- **Admin Login & Portal:** `http://localhost:5173/admin/login` (`dashboard`, `attendees`, `requests`, `notifications`, `faqs`)
- **Backend Health Check:** `http://127.0.0.1:5001/api/health`

## 9. Troubleshooting Common Errors
- **macOS Port 5000 (`403` from AirPlay Receiver):** Fixed by using `FLASK_PORT=5001` and `VITE_API_BASE_URL=http://127.0.0.1:5001`.
- **`503 AI_SERVICE_UNAVAILABLE` in Chatbot:** Expected when `AI_API_KEY` is blank in `backend/.env`. Set a valid key or inspect the seeded approved FAQs shown in the UI.
- **CORS or Session Cookie Issues:** Access frontend via `http://127.0.0.1:5173` or `http://localhost:5173` matching `CORS_ORIGINS`.
- **`/admin/login` Fails on Fresh DB:** Run `backend/scripts/bootstrap_admin.py` first (`admin_users` starts empty by security design).
