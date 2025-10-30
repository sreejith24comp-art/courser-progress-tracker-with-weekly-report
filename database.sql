-- Users table
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    email TEXT UNIQUE,
    -- NEW COLUMN: 0 for regular user, 1 for admin
    is_admin BOOLEAN NOT NULL DEFAULT 0 
);

-- Pre-defined Course Catalog
CREATE TABLE courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    duration TEXT NOT NULL -- e.g., '1 hr 30 mins'
);

-- User progress on courses (Enrollment & Progress Tracking)
CREATE TABLE user_courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    progress_percentage INTEGER NOT NULL DEFAULT 0,
    last_updated DATE NOT NULL,
    is_completed BOOLEAN NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (course_id) REFERENCES courses (id),
    UNIQUE (user_id, course_id)
);

-- Weekly progress log (for the "Courses Progress per Day" chart)
CREATE TABLE weekly_progress (
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL, -- YYYY-MM-DD format
    courses_completed_count INTEGER NOT NULL DEFAULT 0,
    time_spent_minutes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, date),
    FOREIGN KEY (user_id) REFERENCES users (id)
);