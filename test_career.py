import app

client = app.app.test_client()

db = app.sqlite3.connect(app.DATABASE)
row = db.execute(
    "SELECT id, full_name FROM users LIMIT 1"
).fetchone()

print("USER FOUND:", bool(row))

if row:
    with client.session_transaction() as session:
        session["user_id"] = row[0]
        session["user_name"] = row[1]

    response = client.get("/career")

    print("CAREER STATUS:", response.status_code)
    print("CAREER PAGE:", response.request.path)

    if response.status_code == 200:
        print("SUCCESS: Career page loaded!")
    else:
        print(response.data.decode("utf-8", errors="ignore")[:2000])

db.close()