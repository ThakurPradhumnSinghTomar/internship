# Praccel Backend Documentation

## Table of Contents
1. [Project Overview](#project-overview)
2. [Technology Stack](#technology-stack)
3. [Project Structure](#project-structure)
4. [Features](#features)
5. [API Documentation](#api-documentation)
6. [Environment Setup](#environment-setup)
7. [Authentication](#authentication)
8. [WebSocket Integration](#websocket-integration)
9. [Third-Party Services](#third-party-services)
10. [Deployment](#deployment)

## Project Overview
Praccel is a Django-based backend system that appears to be an educational platform with features for students and teachers, including assignment management, classroom interactions, and audio-based learning capabilities.

## Technology Stack
- **Framework**: Django (REST Framework)
- **Database**: PostgreSQL
- **WebSocket**: Channels (Django Channels)
- **Authentication**: JWT (JSON Web Tokens)
- **Documentation**: Swagger/OpenAPI (drf-spectacular)
- **File Storage**: AWS S3 (Production)
- **Cache**: Redis (Production)
- **Form Handling**: django-crispy-forms
- **Rich Text Editor**: CKEditor
- **Security**: reCAPTCHA

## Project Structure
```
praccel-backend-new/
├── config/               # Project configuration
├── praccel/             # Main application directory
│   ├── assignment/      # Assignment management
│   ├── classroom/       # Classroom features
│   ├── core/           # Core functionality
│   ├── school/         # School management
│   ├── trial/          # Trial features
│   ├── users/          # User management
│   └── utils/          # Utility functions
├── docs/               # Project documentation
└── requirements/       # Dependencies for different environments
```

## Features

### 1. User Management
- Custom user model with multiple roles (Student, Teacher)
- JWT-based authentication
- Social authentication support
- User preferences and settings

### 2. Assignment System
- Create and manage assignments
- Assignment submissions
- Audio recording submissions
- Quiz functionality
- Feedback system

### 3. Classroom Features
- Real-time classroom interactions via WebSocket
- Textbook management
- Section and standard management
- Student-teacher interactions

### 4. Analytics
- Student performance tracking
- Reading analytics
- Word analysis
- Assignment analytics

## API Documentation

### Base URL
- Development: http://127.0.0.1:8000
- Production: https://praccel.com

### Main API Endpoints

#### User Management
- \`POST /api/login/\`: User login
- \`POST /api/login/refresh/\`: Refresh JWT token
- \`GET /api/users/\`: User listing
- \`GET /api/students/\`: Student listing
- \`GET /api/teachers/\`: Teacher listing

#### Assignment Management
- \`GET /api/assignments/\`: List assignments
- \`POST /api/assignments/\`: Create assignment
- \`POST /api/submit-recordings/\`: Submit recordings
- \`GET /api/get_quiz/<reading_content_id>/\`: Get quiz
- \`POST /api/quiz/<assignment_id>/\`: Submit quiz responses

#### Classroom
- \`GET /api/classroom/\`: Classroom endpoints
- \`GET /api/teachers/standard-sections/\`: Get standard sections
- \`GET /api/students/dashboard/\`: Student dashboard data

## Environment Setup

### Required Environment Variables
\`\`\`env
# Django
DJANGO_DEBUG=True
DJANGO_SECRET_KEY=your-secret-key
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_ADMIN_URL=admin/

# Database
DATABASE_URL=postgres://user:password@localhost:5432/praccel

# Email
DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
DJANGO_DEFAULT_FROM_EMAIL=noreply@praccel.com
DJANGO_SERVER_EMAIL=noreply@praccel.com

# AWS (Production)
DJANGO_AWS_ACCESS_KEY_ID=
DJANGO_AWS_SECRET_ACCESS_KEY=
DJANGO_AWS_STORAGE_BUCKET_NAME=

# Azure Speech Services
AZURE_REGION=
AZURE_SPEECH_BASE_URL=
AZURE_SPEECH_SUBSCRIPTION_KEY=

# JWT Settings
DJANGO_ACCESS_TOKEN_LIFETIME=60
DJANGO_REFRESH_TOKEN_LIFETIME=1440

# reCAPTCHA
DJANGO_RECAPTCHA_PUBLIC_KEY=
DJANGO_RECAPTCHA_PRIVATE_KEY=

# Voicemaker
VOICEMAKER_API_KEY=
\`\`\`

### Installation Steps

1. Clone the repository
\`\`\`bash
git clone https://github.com/PaleruTech/praccel-backend-new.git
cd praccel-backend-new
\`\`\`

2. Create and activate virtual environment
\`\`\`bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
\`\`\`

3. Install dependencies
\`\`\`bash
pip install -r requirements/local.txt  # for development
pip install -r requirements/production.txt  # for production
\`\`\`

4. Setup database
\`\`\`bash
python manage.py migrate
python manage.py createsuperuser
\`\`\`

5. Run the development server
\`\`\`bash
python manage.py runserver
\`\`\`

## Authentication
The project uses JWT (JSON Web Token) authentication with the following features:
- Token-based authentication
- Access and refresh tokens
- Configurable token lifetime
- Custom user authentication backend

## WebSocket Integration
WebSocket support is implemented using Django Channels for real-time features:
- Classroom interactions
- Assignment notifications
- Trial features

### WebSocket URLs
- Assignment WebSocket: \`ws://domain/ws/assignment/\`
- Classroom WebSocket: \`ws://domain/ws/classroom/\`
- Trial WebSocket: \`ws://domain/ws/trial/\`

## Third-Party Services

### Azure Speech Services
- Used for speech-to-text and text-to-speech features
- Requires Azure subscription and configuration

### AWS S3 (Production)
- Used for storing media files in production
- Requires AWS credentials and bucket configuration

### Redis (Production)
- Used as cache backend in production
- Required for better performance

## Deployment

### Production Settings
- Debug mode disabled
- Secure cookie settings
- AWS S3 for static and media files
- Redis for caching
- Email configuration
- Proper security headers

### Server Requirements
- Python 3.10+
- PostgreSQL
- Redis (for production)
- Nginx (recommended)
- Gunicorn/Uvicorn

### Deployment Steps
1. Set up production environment variables
2. Install production dependencies
3. Collect static files
4. Run migrations
5. Configure Nginx and Gunicorn/Uvicorn
6. Set up SSL certificate
7. Configure domain settings

### Security Considerations
- Always use HTTPS in production
- Properly configure ALLOWED_HOSTS
- Set strong SECRET_KEY
- Enable security middleware
- Configure CORS settings
- Use strong password validators
- Enable reCAPTCHA protection

## Development Workflow

### Git Workflow Steps

1. **Initial Setup** (First time only)
```bash
# Clone the repository
git clone https://github.com/PaleruTech/praccel-backend-new.git
cd praccel-backend-new

# Set up your remote
git remote add origin https://github.com/PaleruTech/praccel-backend-new.git
```

2. **Daily Development Workflow**

```bash
# 1. Update your local main branch
git checkout main
git pull origin main

# 2. Create a new feature branch
git checkout -b feature/your-feature-name

# 3. Make your changes
# ... write your code ...

# 4. Check status of changed files
git status

# 5. Stage your changes
git add .                    # Add all changes
# OR
git add path/to/file        # Add specific files

# 6. Commit your changes with a meaningful message
git commit -m "feat: description of your changes"

# 7. Pull latest changes from main to your feature branch
git checkout main
git pull origin main
git checkout feature/your-feature-name
git rebase main

# 8. Push your changes to remote
git push origin feature/your-feature-name
```

3. **Creating a Pull Request**
- Go to GitHub repository
- Click on "Pull Requests"
- Click "New Pull Request"
- Select your feature branch
- Fill in the PR template with:
  - Description of changes
  - Related issue numbers
  - Testing done
  - Screenshots (if UI changes)
- Request review from team members

4. **Handling Code Review**
```bash
# If changes are requested:
# Make the requested changes
git add .
git commit -m "fix: address review comments"
git push origin feature/your-feature-name
```

5. **After PR is Approved**
```bash
# If no conflicts, merge via GitHub UI
# Then cleanup locally:
git checkout main
git pull origin main
git branch -d feature/your-feature-name
```

### Commit Message Convention

Format: `type: subject`

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, missing semi colons, etc)
- `refactor`: Code refactoring
- `test`: Adding missing tests
- `chore`: Maintenance tasks

Example:
```bash
git commit -m "feat: add user authentication system"
git commit -m "fix: resolve login page redirect issue"
git commit -m "docs: update API documentation"
```

### Branch Naming Convention

Format: `type/description-in-kebab-case`

Examples:
- `feature/user-authentication`
- `bugfix/login-redirect`
- `hotfix/security-patch`
- `docs/api-updates`

### Handling Merge Conflicts

```bash
# 1. Update main
git checkout main
git pull origin main

# 2. Go to your branch
git checkout feature/your-feature-name

# 3. Rebase with main
git rebase main

# 4. If conflicts occur, resolve them in your editor
# Then:
git add .
git rebase --continue

# 5. Force push your branch (since rebase rewrites history)
git push origin feature/your-feature-name -f
```

### Emergency Hotfix Workflow

```bash
# 1. Create hotfix branch from main
git checkout main
git pull origin main
git checkout -b hotfix/critical-bug

# 2. Make your fixes
# ... write your code ...

# 3. Commit and push
git add .
git commit -m "hotfix: fix critical issue xyz"
git push origin hotfix/critical-bug

# 4. Create PR and request immediate review
# 5. After approval, merge to main
```
