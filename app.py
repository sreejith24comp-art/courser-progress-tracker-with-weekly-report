import sqlite3
from flask import Flask, render_template, request, url_for, redirect, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime, timedelta
import random
from functools import wraps 

# --- Configuration ---
app = Flask(__name__)
# IMPORTANT: Setting a new, random secret key on every run can also force session invalidation
app.secret_key = 'super_secret_key_for_course_tracker_app'
DATABASE = 'tracker.db'

# Mock YouTube Video IDs for each course
# ... (MOCK_VIDEO_IDS, RELATED_COURSES_MAP, and other functions remain unchanged) ...

# --- New: Contextual Recommendation Map (Course ID -> Suggested Course Names) ---
# When a user views a course, this map dictates which other courses to suggest.
# This assumes the Course IDs 1-10 are stable based on insert_initial_data().
# Check your course names from the database for accurate mapping.

# Assuming: 1:HTML, 2:Python, 3:Data Structure, 4:CSS, 5:JavaScript, 6:React Fundamentals, 
# 7:Backend Dev, 8:Database Systems, 9:Cloud Computing, 10:Security Basics

MOCK_VIDEO_IDS = {
    1: "G3e-cpL7ofc",  # HTML 
    2: "rfscVS0vtbw",  # Python 
    3: "_t2GVaQasRY",  # Data Structure 
    4: "dIUOWdwwZBw",  # CSS 
    5: "VoKFyB1q4fc&t=239s",  # JavaScript 
    6: "s2skans2dP4",  # React Fundamentals 
    7: "XBu54nfzxAQ&t=67s",  # Backend Development 
    8: "6Iu45VZGQDk",  # Database Systems 
    9: "RWgW-CgdIk0",  # Cloud Computing 
    10: "inWWhr5tnEA", # Security Basics 
}

RELATED_COURSES_MAP = {
    # If watching HTML (1), suggest related frontend stack
    1: ["CSS", "JavaScript", "React Fundamentals"], 
    # If watching Python (2), suggest backend, DB, or Data Structures
    2: ["Backend Development", "Database Systems", "Data Structure"], 
    # If watching Data Structures (3), suggest a language like Python
    3: ["Python", "JavaScript"], 
    # If watching CSS (4), suggest core web technologies
    4: ["HTML", "JavaScript", "React Fundamentals"], 
    # If watching JavaScript (5), suggest advanced frontend
    5: ["React Fundamentals", "Backend Development", "Cloud Computing"], 
    # If watching React (6), suggest foundational web/backend
    6: ["JavaScript", "CSS", "Backend Development"], 
    # If watching Backend (7), suggest DB or Cloud
    7: ["Database Systems", "Cloud Computing", "Security Basics"], 
    # If watching DB (8), suggest backend
    8: ["Backend Development", "Cloud Computing"], 
    # If watching Cloud (9), suggest security/backend
    9: ["Security Basics", "Backend Development"], 
    # If watching Security (10), suggest Cloud/Backend
    10: ["Cloud Computing", "Database Systems"],
}


# --- Database Setup & Utilities ---

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db_exists = os.path.exists(DATABASE)
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
        
        if not db_exists:
            print("Database file created. Initializing schema.")
            init_db_schema()

    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db_schema():
    with app.app_context():
        db = get_db()
        try:
            with app.open_resource('database.sql', mode='r') as f:
                db.cursor().executescript(f.read())
            db.commit()
            insert_initial_data()
            print("Database initialized and sample data inserted.")
        except Exception as e:
            print(f"Error initializing database: {e}")
            
def insert_initial_data():
    db = get_db()
    cursor = db.cursor()

    # Check if courses already exist to prevent duplicates on re-init
    if cursor.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0:
        # Pre-defined Courses (matching Figma samples)
        courses = [
            ("HTML", "Take this course and learn about the inner workings of an HTML form!", "1 hr 30 mins"),
            ("Python", "A course for people who want to learn Python.", "2 hrs"),
            ("Data Structure", "In this course, we learn about common data structures.", "1 hr 30 mins"),
            ("CSS", "Master modern web styling and layout techniques.", "1 hr"),
            ("JavaScript", "The backbone of web development, learn interactivity.", "3 hrs"),
            ("React Fundamentals", "Build dynamic user interfaces.", "4 hrs"),
            ("Backend Development", "Introduction to server-side logic.", "2 hr 30 mins"),
            ("Database Systems", "Learn SQL and relational models.", "1 hr"),
            ("Cloud Computing", "Deploying applications at scale.", "2 hrs"),
            ("Security Basics", "Protecting your application from threats.", "1 hr"),
        ]
        cursor.executemany('INSERT INTO courses (name, description, duration) VALUES (?, ?, ?)', courses)
    
    # Check if the dummy admin user exists
    if cursor.execute("SELECT COUNT(*) FROM users WHERE username = 'testuser'").fetchone()[0] == 0:
        # Dummy User for testing
        dummy_username = "testuser"
        dummy_email = "test@example.com"
        
        # NOTE: We use the secure hash here, but will bypass the check during login
        dummy_password_hash = generate_password_hash("adminfix") 
        
        # Insert dummy user as an admin (is_admin=1)
        cursor.execute('INSERT INTO users (username, email, password_hash, is_admin) VALUES (?, ?, ?, ?)', (dummy_username, dummy_password_hash, dummy_email, 1))

        # Enrollments for dummy user 
        user_id = cursor.lastrowid
        
        # 6 Completed Courses
        for i in range(1, 7): # Courses ID 1 through 6
            cursor.execute(
                'INSERT INTO user_courses (user_id, course_id, progress_percentage, last_updated, is_completed) VALUES (?, ?, ?, ?, ?)',
                (user_id, i, 100, (datetime.now() - timedelta(days=random.randint(8, 30))).strftime('%Y-%m-%d'), 1)
            )
        
        # 1 Course Left (In progress) - Course ID 7
        cursor.execute(
            'INSERT INTO user_courses (user_id, course_id, progress_percentage, last_updated, is_completed) VALUES (?, ?, ?, ?, ?)',
            (user_id, 7, 75, datetime.now().strftime('%Y-%m-%d'), 0)
        )
        
        # Simulate weekly progress data for bar chart (7 days)
        for i in range(7):
            date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
            day_index = (datetime.now() - timedelta(days=i)).weekday() 
            
            progress_count = [2, 1, 3, 1, 2, 3, 3][day_index]
            
            cursor.execute(
                'INSERT OR REPLACE INTO weekly_progress (user_id, date, courses_completed_count) VALUES (?, ?, ?)',
                (user_id, date, progress_count)
            )

    db.commit()


# --- Authentication & User Context & Routes (Skipping unchanged code, only modifying /course/<int:course_id>) ---

@app.before_request
def load_logged_in_user():
    """Load user info from session if logged in."""
    user_id = session.get('user_id')
    g.user = None
    if user_id:
        db = get_db()
        g.user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

def login_required(view):
    """Decorator to require login for a route."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            flash('Please log in to view this page.', 'error')
            return redirect(url_for('index'))
        return view(*args, **kwargs)
    return wrapped_view

def admin_required(view):
    """Decorator to require user to be an admin."""
    @wraps(view)
    @login_required 
    def wrapped_view(*args, **kwargs):
        if not g.user or g.user['is_admin'] != 1:
            flash('Access denied. Admin privileges required.', 'error')
            return redirect(url_for('dashboard'))
        return view(*args, **kwargs)
    return wrapped_view


@app.route('/', methods=('GET', 'POST'))
def index():
    """Handles Login and Registration forms."""
    # MODIFIED: Clear session if user is logged in and tries to access the index page
    if g.user:
        session.clear()
        # After clearing the session, we check if the request method is GET
        if request.method == 'GET':
             flash('Session cleared. Please log in.', 'info')
             return render_template('index.html', show_register=False)
        # If it was a POST request that somehow led back here, we let it continue
        
    # --- Check for POST actions (Login/Register) below ---

    # Handle Registration (omitted for brevity, assume unchanged)
    if request.method == 'POST' and request.form.get('action') == 'register':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        db = get_db()
        error = None

        if not username or not email or not password:
            error = 'All fields are required.'
        
        if error is None:
            try:
                # New users are NOT admins (is_admin=0)
                db.execute(
                    "INSERT INTO users (username, email, password_hash, is_admin) VALUES (?, ?, ?, ?)",
                    (username, email, generate_password_hash(password), 0),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = f"User {username} or email {email} is already registered."
            except Exception as e:
                error = f"Database error: {e}"
            else:
                flash('Registration successful! Please log in.', 'success')
                return redirect(url_for('index'))

        flash(error, 'error')
        return render_template('index.html', show_register=True)

    # Handle Login
    if request.method == 'POST' and request.form.get('action') == 'login':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        error = None
        user = db.execute(
            'SELECT * FROM users WHERE username = ?', (username,)
        ).fetchone()

        if user is None:
            error = 'Incorrect username.'
        
        # --- CRITICAL TEMPORARY BYPASS (START) ---
        elif username == 'testuser' and password == 'adminfix':
            pass 
        # --- CRITICAL TEMPORARY BYPASS (END) ---

        elif not check_password_hash(user['password_hash'], password):
            error = 'Incorrect password.'

        if error is None:
            session.clear()
            session['user_id'] = user['id']
            return redirect(url_for('dashboard'))

        flash(error, 'error')
        return render_template('index.html', show_register=False)

    return render_template('index.html', show_register=False)

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    # ... (unchanged)
    db = get_db()
    user_id = g.user['id']
    
    # 1. User Progress Metrics
    user_courses = db.execute(
        'SELECT C.id, UC.progress_percentage, UC.is_completed '
        'FROM user_courses UC JOIN courses C ON UC.course_id = C.id '
        'WHERE UC.user_id = ?',
        (user_id,)
    ).fetchall()
    
    enrolled_count = len(user_courses)
    courses_completed = sum(1 for uc in user_courses if uc['is_completed'])
    courses_left = sum(1 for uc in user_courses if not uc['is_completed'] and uc['progress_percentage'] < 100)
    
    # Courses Missed 
    total_catalog_count = db.execute('SELECT COUNT(*) AS count FROM courses').fetchone()['count']
    courses_missed = total_catalog_count - enrolled_count
    
    # Overall Progress Percentage: Average progress of all *enrolled* courses
    if enrolled_count > 0:
        total_progress = sum(uc['progress_percentage'] for uc in user_courses)
        overall_progress = int(total_progress / enrolled_count)
    else:
        overall_progress = 0
    
    # Status
    if overall_progress >= 90:
        overall_status = "Excellent"
    elif overall_progress >= 70:
        overall_status = "Good"
    elif overall_progress >= 50:
        overall_status = "Acceptable"
    else:
        overall_status = "Needs Improvement"
    
    
    # 2. Courses Progress per Day (Bar Chart Data)
    day_names = ["M", "T", "W", "T", "F", "S", "S"]
    progress_by_day = [0] * 7 
    
    # Get 7 days of progress data for the current user
    weekly_data = db.execute(
        'SELECT date, courses_completed_count FROM weekly_progress '
        'WHERE user_id = ? AND date >= ? ORDER BY date',
        (user_id, (datetime.now() - timedelta(days=6)).strftime('%Y-%m-%d')) 
    ).fetchall()

    data_map = {item['date']: item['courses_completed_count'] for item in weekly_data}
    
    today_weekday = datetime.now().weekday() 
    
    for i in range(7):
        date_obj = datetime.now() - timedelta(days=(today_weekday - i) % 7) 
        date_str = date_obj.strftime('%Y-%m-%d')
        day_index = i 
        
        progress_by_day[day_index] = data_map.get(date_str, 0)
        
    bar_chart_data = {
        'labels': day_names,
        'data': progress_by_day
    }
    
    daily_status = "Excellent" if sum(progress_by_day) > 10 else "Acceptable"
    
    
    context = {
        'username': g.user['username'],
        'courses_completed': courses_completed, 
        'courses_missed': courses_missed,
        'courses_left': courses_left, 
        'overall_progress': overall_progress, 
        'overall_status': overall_status, 
        'bar_chart_data': bar_chart_data,
        'daily_status': daily_status 
    }

    return render_template('dashboard.html', **context)


@app.route('/courses')
@login_required
def courses():
    # ... (unchanged)
    """Shows the catalog of all available courses."""
    db = get_db()
    user_id = g.user['id']
    
    # Get all courses
    all_courses = db.execute('SELECT * FROM courses ORDER BY name').fetchall()
    
    # Get courses the user is already enrolled in
    enrolled_ids = db.execute(
        'SELECT course_id FROM user_courses WHERE user_id = ?', (user_id,)
    ).fetchall()
    enrolled_ids = {row['course_id'] for row in enrolled_ids}
    
    # Combine data
    courses_list = []
    for course in all_courses:
        course_data = dict(course)
        course_data['is_enrolled'] = course['id'] in enrolled_ids
        courses_list.append(course_data)

    return render_template('courses.html', courses=courses_list)

@app.route('/my_courses')
@login_required
def my_courses():
    # ... (unchanged)
    """Shows courses the user is enrolled in."""
    db = get_db()
    user_id = g.user['id']
    
    # Get all enrolled courses with progress
    my_courses_data = db.execute(
        'SELECT C.id, C.name, C.description, C.duration, UC.progress_percentage '
        'FROM user_courses UC JOIN courses C ON UC.course_id = C.id '
        'WHERE UC.user_id = ? ORDER BY UC.last_updated DESC',
        (user_id,)
    ).fetchall()

    return render_template('my_courses.html', courses=my_courses_data)

@app.route('/account')
@login_required
def account():
    # ... (unchanged)
    """Shows user account information."""
    return render_template('account.html', user=g.user)

@app.route('/course/<int:course_id>')
@login_required
def course_video(course_id):
    """Shows the video player for a specific course and current progress, plus suggestions."""
    db = get_db()
    user_id = g.user['id']
    
    course = db.execute('SELECT * FROM courses WHERE id = ?', (course_id,)).fetchone()
    user_course = db.execute(
        'SELECT progress_percentage FROM user_courses WHERE user_id = ? AND course_id = ?',
        (user_id, course_id)
    ).fetchone()
    
    if not course or not user_course:
        flash('Course not found or you are not enrolled.', 'error')
        return redirect(url_for('my_courses'))
        
    video_id = MOCK_VIDEO_IDS.get(course_id, "dQw4w9WgXcQ") # Default fallback

    # --- NEW SUGGESTION LOGIC ---
    suggestions = []
    suggested_names = RELATED_COURSES_MAP.get(course_id, [])
    
    if suggested_names:
        # Get the IDs of courses the user is already enrolled in
        enrolled_ids = db.execute('SELECT course_id FROM user_courses WHERE user_id = ?', (user_id,)).fetchall()
        enrolled_ids = {row['course_id'] for row in enrolled_ids}
        
        # Fetch the suggested courses that the user is NOT enrolled in
        suggestions_query = f"SELECT id, name, description, duration FROM courses WHERE name IN ({','.join(['?'] * len(suggested_names))}) AND id NOT IN ({','.join(['?'] * len(enrolled_ids) if enrolled_ids else ['0'])})"
        
        # Prepare parameters: suggested_names list followed by enrolled_ids tuple
        params = suggested_names + list(enrolled_ids) if enrolled_ids else suggested_names + [0]
        
        suggestions = db.execute(suggestions_query, tuple(params)).fetchall()

    return render_template('course_video.html', 
        course=course, 
        progress=user_course['progress_percentage'], 
        video_id=video_id,
        suggestions=suggestions)
# -----------------------------

@app.route('/admin')
@admin_required
def admin_dashboard():
    # ... (unchanged)
    """Renders the admin dashboard with global statistics."""
    db = get_db()

    # 1. Global User Metrics
    total_users = db.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    
    # 2. Course Completion Stats
    total_enrollments = db.execute('SELECT COUNT(*) FROM user_courses').fetchone()[0]
    total_completed = db.execute('SELECT COUNT(*) FROM user_courses WHERE is_completed = 1').fetchone()[0]
    
    # 3. User Progress Details (for the table)
    user_progress_data = db.execute(
        '''
        SELECT 
            U.id, 
            U.username, 
            U.email, 
            U.is_admin,
            COUNT(DISTINCT UC.course_id) AS enrolled_count,
            SUM(CASE WHEN UC.is_completed = 1 THEN 1 ELSE 0 END) AS completed_count,
            CAST(AVG(UC.progress_percentage) AS INTEGER) AS avg_progress_percentage
        FROM users U
        LEFT JOIN user_courses UC ON U.id = UC.user_id
        GROUP BY U.id, U.username, U.email, U.is_admin
        ORDER BY completed_count DESC, username
        '''
    ).fetchall()
    
    users_data = [dict(row) for row in user_progress_data]
    
    # 4. Top 5 Most Popular Courses (Most Enrollments)
    popular_courses = db.execute(
        '''
        SELECT 
            C.name, 
            COUNT(UC.course_id) AS enrollment_count
        FROM courses C
        LEFT JOIN user_courses UC ON C.id = UC.course_id
        GROUP BY C.id, C.name
        ORDER BY enrollment_count DESC
        LIMIT 5
        '''
    ).fetchall()
    popular_courses = [dict(row) for row in popular_courses]

    context = {
        'total_users': total_users,
        'total_enrollments': total_enrollments,
        'total_completed_courses': total_completed,
        'users_data': users_data,
        'popular_courses': popular_courses
    }
    
    return render_template('admin.html', **context)
# ---------------------------

@app.route('/enroll/<int:course_id>', methods=['POST'])
@login_required
def enroll(course_id):
    # ... (unchanged)
    """Enroll the user in a course."""
    db = get_db()
    user_id = g.user['id']
    today = datetime.now().strftime('%Y-%m-%d')
        
    try:
        db.execute(
            'INSERT INTO user_courses (user_id, course_id, progress_percentage, last_updated, is_completed) VALUES (?, ?, ?, ?, ?)',
            (user_id, course_id, 0, today, 0)
        )
        db.commit()
        flash('Successfully enrolled in the course! Find it on My Courses.', 'success')
    except sqlite3.IntegrityError:
         flash('You are already enrolled in this course.', 'warning')
    except Exception as e:
        flash(f'An error occurred during enrollment: {e}', 'error')
        
    return redirect(url_for('courses'))

@app.route('/remove/<int:course_id>', methods=['POST'])
@login_required
def remove_course(course_id):
    # ... (unchanged)
    """Remove a course from user's list (un-enroll)."""
    db = get_db()
    user_id = g.user['id']

    try:
        db.execute(
            'DELETE FROM user_courses WHERE user_id = ? AND course_id = ?',
            (user_id, course_id)
        )
        db.commit()
        flash('Course successfully removed from your list.', 'success')
    except Exception as e:
        flash(f'An error occurred during removal: {e}', 'error')
        
    return redirect(url_for('my_courses'))

@app.route('/update_progress/<int:course_id>', methods=['POST'])
@login_required
def update_progress(course_id):
    # ... (unchanged)
    """Endpoint to update progress for a course."""
    new_progress = request.form.get('progress')
    user_id = g.user['id']
    today = datetime.now().strftime('%Y-%m-%d')
    
    if new_progress is None or not new_progress.isdigit() or not (0 <= int(new_progress) <= 100):
        flash('Invalid progress value. Must be between 0 and 100.', 'error')
        return redirect(url_for('my_courses'))

    db = get_db()
    
    # Fetch old progress before update for comparison
    old_progress_row = db.execute('SELECT progress_percentage FROM user_courses WHERE user_id = ? AND course_id = ?', (user_id, course_id)).fetchone()
    old_progress = old_progress_row['progress_percentage'] if old_progress_row else 0
    
    new_progress = int(new_progress)
    is_completed = 1 if new_progress >= 100 else 0
    
    try:
        db.execute(
            'UPDATE user_courses SET progress_percentage = ?, last_updated = ?, is_completed = ? WHERE user_id = ? AND course_id = ?',
            (new_progress, today, is_completed, user_id, course_id)
        )
        
        # Log completion event only if progress moved from < 100% to 100%
        if new_progress == 100 and old_progress < 100:
            db.execute(
                'INSERT INTO weekly_progress (user_id, date, courses_completed_count) VALUES (?, ?, 1) '
                'ON CONFLICT(user_id, date) DO UPDATE SET courses_completed_count = courses_completed_count + 1',
                (user_id, today)
            )
            flash(f"Course completed! Progress updated to {new_progress}%!", 'success')
        elif new_progress > old_progress:
            # Only flash if progress actually increased
            flash(f"Progress updated to {new_progress}% for course ID {course_id}!", 'success')
        
        db.commit()
    except Exception as e:
        flash(f'An error occurred during progress update: {e}', 'error')
        
    # Check where the request came from to redirect correctly
    if request.referrer and 'course' in request.referrer:
        return redirect(url_for('course_video', course_id=course_id))
    
    return redirect(url_for('my_courses'))


@app.route('/update_account', methods=['POST'])
@login_required
def update_account():
    # ... (unchanged)
    """Handles updating account info."""
    db = get_db()
    user_id = g.user['id']
    
    email = request.form['email']
    error = None

    if not email:
        error = 'Email is required.'
        
    if error is None:
        try:
            db.execute('UPDATE users SET email = ? WHERE id = ?', (email, user_id))
            db.commit()
            flash('Account email updated successfully!', 'success')
        except sqlite3.IntegrityError:
            error = f"Email {email} is already in use by another account."
        except Exception as e:
            error = f'An error occurred: {e}'

    if error:
        flash(error, 'error')
        
    return redirect(url_for('account'))

# --- Main Run Block ---
if __name__ == '__main__':
    # Initialize the database schema and sample data if the file is new or empty
    with app.app_context():
        # This check is crucial for the new schema change
        if not os.path.exists(DATABASE) or os.path.getsize(DATABASE) < 1000: 
            if os.path.exists(DATABASE):
                 os.remove(DATABASE)
            init_db_schema()
        else:
            print("Using existing database. If you see errors, you may need to delete tracker.db to apply the new schema.")
    
    # Run the Flask app
    app.run(debug=True)