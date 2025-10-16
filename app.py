from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
from datetime import datetime
from functools import wraps
import json

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-in-production'
app.config['UPLOAD_FOLDER'] = 'static/images'

# Database setup
def init_db():
    conn = sqlite3.connect('vegetable_shop.db')
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Products table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            image_url TEXT,
            stock_quantity INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Orders table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            delivery_address TEXT NOT NULL,
            order_status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Order items table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    ''')
    
    # Feedback table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Insert sample products
    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        sample_products = [
            ('Fresh Tomatoes', 3.99, 'Vegetables', 'Fresh red tomatoes, perfect for cooking', 'https://images.pexels.com/photos/1327838/pexels-photo-1327838.jpeg', 50),
            ('Organic Carrots', 2.49, 'Vegetables', 'Organic carrots, sweet and crunchy', 'https://images.pexels.com/photos/143133/pexels-photo-143133.jpeg', 30),
            ('Green Spinach', 1.99, 'Leafy Greens', 'Fresh spinach leaves, rich in iron', 'https://images.pexels.com/photos/2325446/pexels-photo-2325446.jpeg', 25),
            ('Bell Peppers', 4.99, 'Vegetables', 'Colorful bell peppers, vitamin C rich', 'https://images.pexels.com/photos/1300972/pexels-photo-1300972.jpeg', 40),
            ('Fresh Broccoli', 3.49, 'Vegetables', 'Green broccoli, perfect for healthy meals', 'https://images.pexels.com/photos/47347/broccoli-vegetable-food-healthy-47347.jpeg', 20),
            ('Red Onions', 1.79, 'Vegetables', 'Fresh red onions for all your cooking needs', 'https://images.pexels.com/photos/633540/pexels-photo-633540.jpeg', 60)
        ]
        cursor.executemany(
            'INSERT INTO products (name, price, category, description, image_url, stock_quantity) VALUES (?, ?, ?, ?, ?, ?)',
            sample_products
        )
    
    # Create admin user if not exists
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_admin = TRUE")
    if cursor.fetchone()[0] == 0:
        admin_password = generate_password_hash('admin123')
        cursor.execute(
            'INSERT INTO users (username, email, password_hash, is_admin) VALUES (?, ?, ?, ?)',
            ('admin', 'admin@velanshop.com', admin_password, True)
        )
    
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect('vegetable_shop.db')
    conn.row_factory = sqlite3.Row
    return conn

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        
        conn = get_db_connection()
        user = conn.execute('SELECT is_admin FROM users WHERE id = ?', (session['user_id'],)).fetchone()
        conn.close()
        
        if not user or not user['is_admin']:
            flash('Admin access required')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/products')
def products():
    conn = get_db_connection()
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    
    query = 'SELECT * FROM products WHERE 1=1'
    params = []
    
    if search:
        query += ' AND name LIKE ?'
        params.append(f'%{search}%')
    
    if category:
        query += ' AND category = ?'
        params.append(category)
    
    products = conn.execute(query, params).fetchall()
    categories = conn.execute('SELECT DISTINCT category FROM products').fetchall()
    conn.close()
    
    return render_template('products.html', products=products, categories=categories, search=search, selected_category=category)

@app.route('/add_to_cart/<int:product_id>')
def add_to_cart(product_id):
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    product_id_str = str(product_id)
    
    if product_id_str in cart:
        cart[product_id_str] += 1
    else:
        cart[product_id_str] = 1
    
    session['cart'] = cart
    flash('Product added to cart!')
    return redirect(url_for('products'))

@app.route('/cart')
def cart():
    if 'cart' not in session or not session['cart']:
        return render_template('cart.html', cart_items=[], total=0)
    
    conn = get_db_connection()
    cart_items = []
    total = 0
    
    for product_id, quantity in session['cart'].items():
        product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        if product:
            item_total = product['price'] * quantity
            cart_items.append({
                'product': product,
                'quantity': quantity,
                'item_total': item_total
            })
            total += item_total
    
    conn.close()
    return render_template('cart.html', cart_items=cart_items, total=total)

@app.route('/update_cart', methods=['POST'])
def update_cart():
    product_id = request.form['product_id']
    action = request.form['action']
    
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    
    if action == 'increase':
        cart[product_id] = cart.get(product_id, 0) + 1
    elif action == 'decrease':
        if product_id in cart:
            cart[product_id] -= 1
            if cart[product_id] <= 0:
                del cart[product_id]
    elif action == 'remove':
        if product_id in cart:
            del cart[product_id]
    
    session['cart'] = cart
    return redirect(url_for('cart'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        if not username or not email or not password:
            flash('All fields are required')
            return render_template('register.html')
        
        conn = get_db_connection()
        existing_user = conn.execute('SELECT id FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
        
        if existing_user:
            flash('Username or email already exists')
            conn.close()
            return render_template('register.html')
        
        password_hash = generate_password_hash(password)
        conn.execute('INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                    (username, email, password_hash))
        conn.commit()
        conn.close()
        
        flash('Registration successful! Please login.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = user['is_admin']
            flash(f'Welcome, {user["username"]}!')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out')
    return redirect(url_for('index'))

@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    if 'cart' not in session or not session['cart']:
        flash('Your cart is empty')
        return redirect(url_for('cart'))
    
    if request.method == 'POST':
        delivery_address = request.form['delivery_address']
        
        if not delivery_address:
            flash('Delivery address is required')
            return render_template('checkout.html')
        
        conn = get_db_connection()
        
        # Calculate total
        total = 0
        for product_id, quantity in session['cart'].items():
            product = conn.execute('SELECT price FROM products WHERE id = ?', (product_id,)).fetchone()
            if product:
                total += product['price'] * quantity
        
        # Create order
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO orders (user_id, total_amount, delivery_address) VALUES (?, ?, ?)',
            (session['user_id'], total, delivery_address)
        )
        order_id = cursor.lastrowid
        
        # Add order items
        for product_id, quantity in session['cart'].items():
            product = conn.execute('SELECT price FROM products WHERE id = ?', (product_id,)).fetchone()
            if product:
                cursor.execute(
                    'INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)',
                    (order_id, product_id, quantity, product['price'])
                )
        
        conn.commit()
        conn.close()
        
        # Clear cart
        session.pop('cart', None)
        flash('Order placed successfully!')
        return redirect(url_for('order_history'))
    
    return render_template('checkout.html')

@app.route('/order_history')
@login_required
def order_history():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.*, 
               GROUP_CONCAT(p.name || ' x' || oi.quantity) as items
        FROM orders o
        LEFT JOIN order_items oi ON o.id = oi.order_id
        LEFT JOIN products p ON oi.product_id = p.id
        WHERE o.user_id = ?
        GROUP BY o.id
        ORDER BY o.created_at DESC
    ''', (session['user_id'],)).fetchall()
    conn.close()
    
    return render_template('order_history.html', orders=orders)

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        message = request.form['message']
        
        if not name or not email or not message:
            flash('All fields are required')
            return render_template('contact.html')
        
        conn = get_db_connection()
        conn.execute('INSERT INTO feedback (name, email, message) VALUES (?, ?, ?)',
                    (name, email, message))
        conn.commit()
        conn.close()
        
        flash('Thank you for your feedback!')
        return redirect(url_for('contact'))
    
    return render_template('contact.html')

# Admin routes
@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db_connection()
    
    # Get statistics
    total_products = conn.execute('SELECT COUNT(*) as count FROM products').fetchone()['count']
    total_orders = conn.execute('SELECT COUNT(*) as count FROM orders').fetchone()['count']
    total_users = conn.execute('SELECT COUNT(*) as count FROM users WHERE is_admin = FALSE').fetchone()['count']
    
    recent_orders = conn.execute('''
        SELECT o.*, u.username
        FROM orders o
        JOIN users u ON o.user_id = u.id
        ORDER BY o.created_at DESC
        LIMIT 10
    ''').fetchall()
    
    conn.close()
    
    return render_template('admin/dashboard.html', 
                         total_products=total_products,
                         total_orders=total_orders,
                         total_users=total_users,
                         recent_orders=recent_orders)

@app.route('/admin/products')
@admin_required
def admin_products():
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products ORDER BY created_at DESC').fetchall()
    conn.close()
    
    return render_template('admin/products.html', products=products)

@app.route('/admin/add_product', methods=['GET', 'POST'])
@admin_required
def admin_add_product():
    if request.method == 'POST':
        name = request.form['name']
        price = float(request.form['price'])
        category = request.form['category']
        description = request.form['description']
        image_url = request.form['image_url']
        stock_quantity = int(request.form['stock_quantity'])
        
        conn = get_db_connection()
        conn.execute(
            'INSERT INTO products (name, price, category, description, image_url, stock_quantity) VALUES (?, ?, ?, ?, ?, ?)',
            (name, price, category, description, image_url, stock_quantity)
        )
        conn.commit()
        conn.close()
        
        flash('Product added successfully!')
        return redirect(url_for('admin_products'))
    
    return render_template('admin/add_product.html')

@app.route('/admin/edit_product/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def admin_edit_product(product_id):
    conn = get_db_connection()
    
    if request.method == 'POST':
        name = request.form['name']
        price = float(request.form['price'])
        category = request.form['category']
        description = request.form['description']
        image_url = request.form['image_url']
        stock_quantity = int(request.form['stock_quantity'])
        
        conn.execute(
            'UPDATE products SET name=?, price=?, category=?, description=?, image_url=?, stock_quantity=? WHERE id=?',
            (name, price, category, description, image_url, stock_quantity, product_id)
        )
        conn.commit()
        flash('Product updated successfully!')
        return redirect(url_for('admin_products'))
    
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    return render_template('admin/edit_product.html', product=product)

@app.route('/admin/delete_product/<int:product_id>')
@admin_required
def admin_delete_product(product_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    
    flash('Product deleted successfully!')
    return redirect(url_for('admin_products'))

@app.route('/admin/orders')
@admin_required
def admin_orders():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.*, u.username, u.email,
               GROUP_CONCAT(p.name || ' x' || oi.quantity) as items
        FROM orders o
        JOIN users u ON o.user_id = u.id
        LEFT JOIN order_items oi ON o.id = oi.order_id
        LEFT JOIN products p ON oi.product_id = p.id
        GROUP BY o.id
        ORDER BY o.created_at DESC
    ''').fetchall()
    conn.close()
    
    return render_template('admin/orders.html', orders=orders)

@app.route('/admin/feedback')
@admin_required
def admin_feedback():
    conn = get_db_connection()
    feedback = conn.execute('SELECT * FROM feedback ORDER BY created_at DESC').fetchall()
    conn.close()
    
    return render_template('admin/feedback.html', feedback=feedback)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)