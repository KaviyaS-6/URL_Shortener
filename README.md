# URL Shortener — Full-Stack Web Application

A full-stack URL shortening application built with **FastAPI, React, TypeScript, and MongoDB**. It allows users to create short URLs, manage their links, authenticate securely, and track click activity.

The project focuses on backend API development, database design, authentication, redirect handling, background analytics, testing, and deployment.

## Live Application

- **Frontend:** https://url-shortener-frontend-gz9j.onrender.com
- **Backend:** https://url-shortener-adx9.onrender.com
- **GitHub:** https://github.com/KaviyaS-6/URL_Shortener

> The application is deployed on Render. Services using free-tier infrastructure may experience cold starts and variable response times.

---

## 1. Features

### URL Shortening
- Convert long URLs into compact, shareable URLs.
- Generate random six-character short codes dynamically.
- Support custom short codes.
- Validate URL input.
- Prevent duplicate short codes using a MongoDB unique index.
- Retry short-code generation when a collision occurs.

### User Authentication
- User registration and login.
- Password hashing using Argon2.
- JWT-based authentication.
- Token expiration and authentication validation.
- Protected endpoints for user-specific link management.

### Link Management
- Create and manage shortened URLs.
- Retrieve links associated with the authenticated user.
- Maintain URL ownership.

### Click Analytics
- Track individual click events.
- Maintain click counts.
- Store click-event timestamps.
- Separate click-event records from URL mapping records.
- Process analytics through background tasks so analytics work does not need to delay the redirect response.

### Backend Engineering
- REST API development using FastAPI.
- MongoDB database integration.
- Database indexes for efficient lookups.
- Collision handling.
- Error handling and input validation.
- CORS configuration.
- Performance measurement and load testing.

---

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | React, TypeScript |
| Frontend build tool | Vite |
| Database | MongoDB Atlas |
| Authentication | JWT |
| Password hashing | Argon2 using pwdlib |
| Database driver | PyMongo |
| Backend testing | Pytest |
| Load testing | Locust |
| Backend hosting | Render Web Service |
| Frontend hosting | Render Static Site |
| Version control | Git, GitHub |

---

## 3. System Architecture

```text
                    USER
                      |
                      v
           React + TypeScript Frontend
                      |
                HTTP / REST API
                      |
                      v
              FastAPI Backend
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
     Authentication  URL       Analytics
       (JWT)        Service     Processing
          |           |           |
          +-----------+-----------+
                      |
                      v
                MongoDB Atlas
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
         users       urls     click_events
```

### Main Components

**Frontend**

The React application provides the user interface for registration, login, URL creation, link management, and analytics.

**Backend**

FastAPI handles authentication, URL generation, redirects, database operations, and analytics processing.

**Database**

MongoDB Atlas stores user accounts, URL mappings, and click-event records.

**Background Analytics**

Click-event insertion and click-count updates are performed through background processing initiated by the backend.

---

## 4. URL Shortening Workflow

The application generates short codes dynamically rather than using predefined or hardcoded URL mappings.

### Short-Code Generation

The backend uses Python's `secrets` module to generate a random six-character code.

The character set contains:

- 26 lowercase letters
- 26 uppercase letters
- 10 digits

Total possible combinations:

```text
62^6 = 56,800,235,584
```

This provides approximately 56.8 billion possible combinations.

### Collision Handling

Random code generation does not guarantee that a generated code is unused.

To handle collisions:

1. Generate a random short code.
2. Attempt to insert the URL mapping into MongoDB.
3. MongoDB's unique index on `short_code` prevents duplicate values.
4. If a duplicate-key error occurs, generate another code.
5. Retry up to five attempts.
6. Return an error if all attempts fail.

This provides database-enforced uniqueness rather than relying only on application-level checks.

### URL Creation Flow

```text
Client submits long URL
        |
        v
FastAPI validates request
        |
        v
Generate random short code
        |
        v
Insert mapping into MongoDB
        |
        v
Check unique index
        |
   +----+----+
   |         |
 Unique    Collision
   |         |
   v         v
 Return    Retry with
 short URL new code
```

---

## 5. Redirect Workflow

Redirect handling is the central operation of a URL shortener.

When a user opens a shortened URL:

1. The backend extracts the short code.
2. It searches the MongoDB `urls` collection.
3. It retrieves the corresponding original URL.
4. It initiates click analytics processing.
5. It returns an HTTP `307 Temporary Redirect` response.
6. The browser navigates to the original URL.

```text
User opens short URL
        |
        v
Extract short code
        |
        v
MongoDB lookup
        |
        v
Retrieve original URL
        |
        +----------------------+
        |                      |
        v                      v
Return HTTP 307          Background analytics
Redirect                 - Insert click event
        |                 - Update click count
        v
Browser opens
original URL
```

The redirect response and analytics operations are separated to reduce the work required before returning the redirect.

---

## 6. Database Design

The application uses MongoDB Atlas with three main collections.

### `users`

Stores registered user information.

The collection includes user identity and securely hashed password information.

A unique index on email prevents duplicate user accounts.

### `urls`

Stores shortened URL mappings and ownership information.

Important fields include:

- `short_code`
- `long_url`
- `created_at`
- `clicks`
- User ownership information

Indexes:

- Unique index on `short_code`.
- Partial unique index for the owner-specific deduplication key.

### `click_events`

Stores individual click-event records separately from URL mappings.

Important information includes:

- `short_code`
- `clicked_at`

Index:

```text
(short_code, clicked_at DESC)
```

This index supports retrieving click events for a short code in chronological order.

### Why Separate Click Events?

Separating URL mappings from click-event records avoids storing every click as an increasingly large embedded array inside a URL document.

It also provides a separate collection for retrieving click history and analyzing individual events.

---

## 7. Authentication and Security

### Password Hashing

Passwords are hashed using Argon2 through the `pwdlib` library.

The application stores password hashes rather than plaintext passwords.

### JWT Authentication

After successful login, the backend generates a signed JWT access token.

The token contains:

- Subject (`sub`) identifying the user.
- Issued-at time (`iat`).
- Expiration time (`exp`).

The configured token expiration is 30 minutes.

The frontend stores the access token in `sessionStorage` and includes it in authenticated API requests.

### Security Practices

- Password hashing using Argon2.
- JWT-based authentication.
- Protected API endpoints.
- Environment variables for sensitive configuration.
- MongoDB unique indexes for data integrity.
- CORS configuration for frontend/backend communication.

---

## 8. API Overview

The backend exposes REST endpoints for authentication, URL creation, redirects, and link management.

| Endpoint | Method | Purpose |
|---|---|---|
| `/auth/login` | POST | Authenticate user and return JWT |
| `/shorten` | POST | Create a shortened URL |
| `/links` | GET | Retrieve authenticated user's links |
| `/{short_code}` | GET | Redirect to original URL |

The application also includes user registration and other account-related functionality.

Interactive API documentation is available through FastAPI's Swagger UI:

```text
https://url-shortener-adx9.onrender.com/docs
```

---

## 9. Performance Testing

Performance testing was performed using **Locust**, a Python-based load-testing tool.

The objective was to evaluate application behavior under concurrent virtual users and measure response times for important API operations.

### Test Scenarios

The Locust test covers:

- User login.
- URL creation.
- Link history retrieval.
- Short URL redirection.

Virtual users authenticate and then execute a weighted mix of application requests.

The test configuration uses environment variables for test-account credentials rather than hardcoding credentials in the test file.

### Successful Load-Test Runs

The following are selected successful test runs recorded during development.

| Virtual users | Duration | Total requests | Failures |
|---:|---:|---:|---:|
| 5 | 2 minutes | 273 | 0 |
| 10 | 1 minute | 229 | 0 |
| 10 | 1 minute | 219 | 0 |

### Detailed 10-User Test

One successful 10-user, 1-minute test produced these results:

| Endpoint | Requests | Average response time |
|---|---:|---:|
| Login | 10 | 6,908 ms |
| Link history | 59 | 494 ms |
| URL creation | 28 | 616 ms |
| Redirect | 132 | 239 ms |

Overall results:

| Metric | Result |
|---|---:|
| Total requests | 229 |
| Failed requests | 0 |
| Average response time | 642 ms |
| Median response time | 270 ms |
| P95 response time | 3,100 ms |
| P99 response time | 8,500 ms |
| Throughput | 3.86 requests/second |

The high tail latency was influenced by slow login requests. Redirect requests were considerably faster in this test.

### Additional 5-User Test

A later successful 5-user, 2-minute test produced:

| Metric | Result |
|---|---:|
| Total requests | 37 |
| Failed requests | 0 |
| Average response time | 946.7 ms |
| Median response time | 310 ms |
| P95 response time | 5,000 ms |
| P99 response time | 5,200 ms |
| Throughput | 1.7 requests/second |

This was a smaller test with only five login samples, so its aggregate latency should not be treated as a stable benchmark.

### Important Performance Observations

- Redirect requests showed lower response times than login requests in the successful tests.
- Login response times were relatively high on the hosted environment.
- MongoDB operations and password verification are among the operations worth investigating when analyzing authentication latency.
- Render free-tier behavior, cold starts, and network conditions can affect measurements.
- Some heavier test attempts produced HTTP 401 and HTTP 502 failures. Their root cause was not conclusively established.

These results represent development-stage testing, not a guarantee of production-scale capacity.

---

## 10. Backend Timing Instrumentation

In addition to Locust, backend timing logs were used to measure individual operations.

Recent Render logs showed examples such as:

```text
Redirect lookup time: 60.76 ms

Background analytics:
event_insert = 54.65 ms
click_update = 262.69 ms
```

Across the observed requests, redirect lookup was commonly around 49–66 ms, with occasional higher values.

These measurements represent individual backend operations. They are not equivalent to the complete end-to-end response time observed by a browser or Locust.

Timing instrumentation helped identify where backend processing time was being spent.

---

## 11. Automated Testing

Backend tests were executed using Pytest.

Last recorded test result:

```text
25 passed
1 skipped
```

There was also an AnyIO deprecation warning.

The tests provide automated checks for backend functionality and help validate changes during development.

---

## 12. Deployment

The application is deployed using Render and MongoDB Atlas.

### Frontend Deployment

- Platform: Render Static Site
- Framework: React
- Build tool: Vite
- Build command:

```bash
npm ci && npm run build
```

- Publish directory:

```text
dist
```

### Backend Deployment

- Platform: Render Web Service
- Framework: FastAPI
- Server: Uvicorn

Build command:

```bash
pip install -r requirements.txt
```

Start command:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

### Environment Configuration

The application uses environment variables for configuration.

Backend variables include:

```text
MONGO_URL
JWT_SECRET_KEY
BASE_URL
FRONTEND_ORIGINS
```

Frontend configuration:

```text
VITE_API_BASE_URL
```

Actual secrets and database credentials must be configured in the hosting environment and must never be committed to GitHub.

---

## 13. Running Locally

### Prerequisites

- Python 3.10+
- Node.js and npm
- MongoDB Atlas account or a MongoDB instance
- Git

### Clone the Repository

```bash
git clone https://github.com/KaviyaS-6/URL_Shortener.git
cd URL_Shortener
```

### Backend Setup

Create a virtual environment:

```bash
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the backend environment variables in a `.env` file:

```env
MONGO_URL=your_mongodb_connection_string
JWT_SECRET_KEY=your_secret_key
BASE_URL=http://127.0.0.1:8000
FRONTEND_ORIGINS=http://localhost:5173
```

Start the backend:

```bash
uvicorn main:app --reload
```

Backend:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
```

Configure the frontend environment variable:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Start the frontend:

```bash
npm run dev
```

The frontend will be available at:

```text
http://localhost:5173
```

---

## 14. Running Automated Tests

Run backend tests from the project root:

```bash
pytest -q
```

---

## 15. Running Load Tests with Locust

Install Locust if it is not already installed:

```bash
pip install locust
```

Set the test-account credentials in PowerShell:

```powershell
$env:LOADTEST_EMAIL = Read-Host "Test account email"
$secure = Read-Host "Test account password" -AsSecureString
$env:LOADTEST_PASSWORD = [Net.NetworkCredential]::new("", $secure).Password
```

Start Locust:

```powershell
python -m locust -f locustfile.py --host https://url-shortener-adx9.onrender.com
```

Open the Locust dashboard:

```text
http://localhost:8089
```

Enter the desired number of virtual users, spawn rate, and test duration.

Use a dedicated test account and avoid running high-load tests against services without permission.

---

## 16. Engineering Decisions and Trade-offs

### Random Short Codes

**Decision:** Use secure random six-character codes.

**Reason:** Provides a large code space without requiring a centralized sequential ID generator.

**Trade-off:** Random generation can produce collisions, so the database unique index and retry mechanism are necessary.

### MongoDB

**Decision:** Use MongoDB Atlas for URL mappings, users, and click events.

**Reason:** Flexible document storage and managed cloud database hosting.

**Trade-off:** Query patterns and indexes must be designed carefully as data grows.

### JWT Authentication

**Decision:** Use signed JWT access tokens.

**Reason:** Allows the backend to validate authenticated requests using token claims.

**Trade-off:** Token expiration, storage, and secret management must be handled carefully.

### Background Analytics

**Decision:** Separate analytics operations from the redirect response.

**Reason:** Keep the redirect path focused on retrieving the original URL and returning the redirect.

**Trade-off:** Background processing is not the same as a durable message queue. A process failure can affect work that has not yet completed.

---

## 17. Future Improvements

Potential improvements for a larger-scale version include:

- Redis cache-aside for frequently accessed short URLs.
- More detailed latency monitoring and tracing.
- Asynchronous database operations where appropriate.
- Durable event processing using a message queue.
- Rate limiting and abuse prevention.
- More comprehensive integration and failure testing.
- Improved deployment monitoring and observability.

These are potential future improvements and are not claimed as implemented features in the current version.

---

## 18. Key Learnings

Through this project, I gained practical experience with:

- Designing and building REST APIs.
- Developing a full-stack application.
- Implementing JWT authentication.
- Secure password hashing.
- MongoDB schema and index design.
- Handling unique-key collisions.
- Designing URL redirect workflows.
- Background processing.
- Automated backend testing.
- Concurrent load testing with Locust.
- Deployment and environment configuration.
- Measuring and interpreting response-time metrics.

---

## Author

**Kaviya S.**

B.Tech — Artificial Intelligence and Data Science

GitHub: https://github.com/KaviyaS-6

---

*This project was developed as a hands-on exercise in backend engineering, full-stack development, database design, authentication, performance testing, and deployment.*
