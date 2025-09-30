from flask import Flask, render_template_string, request, redirect, flash, session
import os
import pandas as pd
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import psycopg2
from urllib.parse import urlparse
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'precision-tune-secure-key-2024')


# Database configuration
def get_database_url():
    if os.environ.get('DATABASE_URL'):
        return os.environ.get('DATABASE_URL')
    else:
        # For local development
        return "postgresql://username:password@localhost/ptac"


def get_db_connection():
    try:
        conn = psycopg2.connect(get_database_url())
        return conn
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        return None


def init_database():
    conn = get_db_connection()
    if not conn:
        return False

    try:
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(80) UNIQUE NOT NULL,
                password_hash VARCHAR(120) NOT NULL,
                branch VARCHAR(50) NOT NULL,
                role VARCHAR(20) DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                branch VARCHAR(50) NOT NULL,
                part_type VARCHAR(100) NOT NULL,
                part_number VARCHAR(50) NOT NULL,
                quantity INTEGER NOT NULL,
                ordered_by VARCHAR(50),
                order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status VARCHAR(20) DEFAULT 'Pending'
            )
        ''')

        admin_password = generate_password_hash('admin123')
        cursor.execute('''
            INSERT INTO users (username, password_hash, branch, role) 
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (username) DO NOTHING
        ''', ('admin', admin_password, 'Head Office', 'admin'))

        conn.commit()
        logger.info("✅ Database initialized successfully!")
        return True

    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


PARTS_CATALOG = {
    "Engine Oil": ["5W-30 Synthetic", "10W-40 Conventional", "0W-20 Full Synthetic"],
    "Oil Filter": ["Standard Filter", "Premium Filter", "Heavy Duty Filter"],
    "Air Filter": ["Standard Air Filter", "Performance Air Filter", "Cabin Air Filter"],
    "Brake System": ["Front Brake Pads", "Rear Brake Pads", "Brake Rotors"],
    "Spark Plugs": ["Copper Spark Plug", "Iridium Spark Plug", "Platinum Spark Plug"],
    "Batteries": ["12V 40Ah Battery", "12V 60Ah Battery", "12V 75Ah Battery"]
}

BRANCHES = [f"Branch {i:02d}" for i in range(1, 64)]


def get_login_html():
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Precision Tune Auto Care</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    </head>
    <body class="bg-light">
        <div class="container mt-5">
            <div class="row justify-content-center">
                <div class="col-md-6">
                    <div class="card shadow">
                        <div class="card-header bg-primary text-white text-center">
                            <h3>🏎️ Precision Tune Auto Care</h3>
                            <p class="mb-0">Oman - 63 Branches Order System</p>
                        </div>
                        <div class="card-body">
                            <form method="POST" action="/login">
                                <div class="mb-3">
                                    <label class="form-label">Username</label>
                                    <input type="text" name="username" class="form-control" required>
                                </div>
                                <div class="mb-3">
                                    <label class="form-label">Password</label>
                                    <input type="password" name="password" class="form-control" required>
                                </div>
                                <button type="submit" class="btn btn-primary w-100">Login</button>
                            </form>
                            <div class="mt-3 p-3 bg-light rounded">
                                <small class="text-muted">
                                    <strong>Demo Access:</strong><br>
                                    Username: admin<br>
                                    Password: admin123
                                </small>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </body>
    </html>
    '''


def get_dashboard_html(user_branch, username, total_orders, recent_orders, is_admin=False):
    orders_html = ""
    for order in recent_orders:
        orders_html += f'''
        <div class="card mb-2">
            <div class="card-body py-2">
                <div class="d-flex justify-content-between">
                    <strong>#{order[0]}</strong>
                    <span class="badge bg-warning">{order[4]} pcs</span>
                </div>
                <div>{order[2]}</div>
                <small class="text-muted">{order[3]} • {order[6].strftime('%Y-%m-%d %H:%M')}</small>
            </div>
        </div>
        '''

    if not orders_html:
        orders_html = '<p class="text-muted text-center">No orders yet</p>'

    admin_btn = '<a href="/admin" class="btn btn-warning w-100 mt-2">Admin Panel</a>' if is_admin else ''

    return f'''
    <!DOCTYPE html>
    <html>
    <head>
        <title>{user_branch} - Dashboard</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    </head>
    <body>
        <nav class="navbar navbar-dark bg-dark">
            <div class="container">
                <span class="navbar-brand">🏎️ Precision Tune Auto Care</span>
                <span class="navbar-text">
                    {user_branch} | <a href="/logout" class="text-light">Logout</a>
                </span>
            </div>
        </nav>

        <div class="container mt-4">
            <h2>{user_branch} - Dashboard</h2>
            <p>Welcome back, {username}!</p>

            <div class="row mb-4">
                <div class="col-md-4">
                    <div class="card text-white bg-primary">
                        <div class="card-body text-center">
                            <h3>{total_orders}</h3>
                            <p>Total Orders</p>
                        </div>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="card text-white bg-success">
                        <div class="card-body text-center">
                            <h3>{len(recent_orders)}</h3>
                            <p>Recent Orders</p>
                        </div>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="card text-white bg-info">
                        <div class="card-body text-center">
                            <h3>63</h3>
                            <p>Branches</p>
                        </div>
                    </div>
                </div>
            </div>

            <div class="row">
                <div class="col-md-8">
                    <div class="card">
                        <div class="card-header bg-success text-white">
                            <h5 class="mb-0">Place New Order</h5>
                        </div>
                        <div class="card-body">
                            <form method="POST" action="/place_order">
                                <div class="row g-3">
                                    <div class="col-md-4">
                                        <label class="form-label">Part Type</label>
                                        <select name="part_type" class="form-select" required>
                                            <option value="">Select Type</option>
                                            <option value="Engine Oil">Engine Oil</option>
                                            <option value="Oil Filter">Oil Filter</option>
                                            <option value="Air Filter">Air Filter</option>
                                            <option value="Brake System">Brake System</option>
                                            <option value="Spark Plugs">Spark Plugs</option>
                                            <option value="Batteries">Batteries</option>
                                        </select>
                                    </div>
                                    <div class="col-md-4">
                                        <label class="form-label">Part Number</label>
                                        <input type="text" name="part_number" class="form-control" placeholder="OIL-5W30-SYN" required>
                                    </div>
                                    <div class="col-md-2">
                                        <label class="form-label">Quantity</label>
                                        <input type="number" name="quantity" class="form-control" value="1" min="1" required>
                                    </div>
                                    <div class="col-md-2">
                                        <label class="form-label">&nbsp;</label>
                                        <button type="submit" class="btn btn-success w-100">Order</button>
                                    </div>
                                </div>
                            </form>
                        </div>
                    </div>
                </div>

                <div class="col-md-4">
                    <div class="card">
                        <div class="card-header bg-primary text-white">
                            <h5 class="mb-0">Recent Orders</h5>
                        </div>
                        <div class="card-body">
                            {orders_html}
                        </div>
                    </div>
                    <a href="/export_orders" class="btn btn-success w-100 mt-3">Export to Excel</a>
                    {admin_btn}
                </div>
            </div>
        </div>
    </body>
    </html>
    '''


@app.route('/')
def home():
    return redirect('/login')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        if not conn:
            flash('System maintenance in progress. Please try later.')
            return get_login_html()

        try:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE username = %s', (username,))
            user = cursor.fetchone()

            if user and check_password_hash(user[2], password):
                session['user'] = {
                    'id': user[0],
                    'username': user[1],
                    'branch': user[3],
                    'role': user[4]
                }
                flash(f'Welcome back, {user[3]}!')
                return redirect('/dashboard')
            else:
                flash('Invalid username or password')
        except Exception as e:
            flash('System error. Please try again.')
            logger.error(f"Login error: {e}")
        finally:
            conn.close()

    return get_login_html()


@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/login')

    conn = get_db_connection()
    if not conn:
        flash('System maintenance in progress.')
        return redirect('/login')

    try:
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM orders WHERE branch = %s ORDER BY order_date DESC LIMIT 10',
                       (session['user']['branch'],))
        orders = cursor.fetchall()

        cursor.execute('SELECT COUNT(*) FROM orders WHERE branch = %s', (session['user']['branch'],))
        total_orders = cursor.fetchone()[0]

        is_admin = session['user']['role'] == 'admin'

        return get_dashboard_html(
            session['user']['branch'],
            session['user']['username'],
            total_orders,
            orders,
            is_admin
        )
    except Exception as e:
        flash('System error. Please try again.')
        logger.error(f"Dashboard error: {e}")
        return redirect('/login')
    finally:
        conn.close()


@app.route('/place_order', methods=['POST'])
def place_order():
    if 'user' not in session:
        return redirect('/login')

    try:
        part_type = request.form['part_type']
        part_number = request.form['part_number']
        quantity = int(request.form['quantity'])

        if quantity <= 0 or quantity > 1000:
            flash('Quantity must be between 1 and 1000')
            return redirect('/dashboard')

        conn = get_db_connection()
        if not conn:
            flash('System maintenance in progress.')
            return redirect('/dashboard')

        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO orders (branch, part_type, part_number, quantity, ordered_by)
            VALUES (%s, %s, %s, %s, %s)
        ''', (session['user']['branch'], part_type, part_number, quantity, session['user']['username']))

        conn.commit()
        flash(f'✅ Order placed successfully! {quantity} x {part_number}')

    except Exception as e:
        flash(f'Error: {str(e)}')
        logger.error(f"Place order error: {e}")
    finally:
        if conn:
            conn.close()

    return redirect('/dashboard')


@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out successfully.')
    return redirect('/login')


@app.route('/export_orders')
def export_orders():
    if 'user' not in session:
        return redirect('/login')

    try:
        conn = get_db_connection()
        if not conn:
            flash('System maintenance in progress.')
            return redirect('/dashboard')

        cursor = conn.cursor()

        if session['user']['role'] == 'admin':
            cursor.execute('SELECT * FROM orders')
            filename = f'ptac_all_orders_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'
        else:
            cursor.execute('SELECT * FROM orders WHERE branch = %s', (session['user']['branch'],))
            filename = f'ptac_{session["user"]["branch"]}_orders_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'

        orders = cursor.fetchall()
        conn.close()

        orders_data = []
        for order in orders:
            orders_data.append({
                'Order ID': order[0],
                'Branch': order[1],
                'Part Type': order[2],
                'Part Number': order[3],
                'Quantity': order[4],
                'Ordered By': order[5],
                'Order Date': order[6].strftime('%Y-%m-%d %H:%M:%S'),
                'Status': order[7]
            })

        df = pd.DataFrame(orders_data)
        df.to_excel(filename, index=False)

        flash(f'📊 Excel file exported: {filename}')

    except Exception as e:
        flash(f'Export error: {str(e)}')
        logger.error(f"Export error: {e}")

    return redirect('/dashboard')


if __name__ == '__main__':
    if init_database():
        port = int(os.environ.get('PORT', 5000))
        print("🚀 Precision Tune Auto Care System Started")
        print(f"📍 Running on port {port}")
        print("👤 Login: admin / admin123")
        app.run(host='0.0.0.0', port=port, debug=False)
    else:
        print("❌ Failed to initialize database")