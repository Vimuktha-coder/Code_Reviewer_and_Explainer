"""Sample snippets with deliberately planted issues, used by the UI demo and the eval harness."""

from __future__ import annotations

PYTHON_SAMPLE = '''import sqlite3

def get_user(db, username):
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE name = '" + username + "'")
    row = cur.fetchone()
    return row

def average(nums):
    total = 0
    for i in range(len(nums)):
        total = total + nums[i]
    return total / len(nums)

def find_dupes(items):
    dupes = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j] and items[i] not in dupes:
                dupes.append(items[i])
    return dupes
'''

JAVASCRIPT_SAMPLE = '''async function loadUsers(ids) {
  const users = [];
  ids.forEach(async (id) => {
    const res = await fetch("/api/users/" + id);
    users.push(await res.json());
  });
  return users;
}

function render(user) {
  document.getElementById("profile").innerHTML = "<h1>" + user.name + "</h1>";
}
'''

# display name -> (filename, code)
SAMPLES: dict[str, tuple[str, str]] = {
    "Python · SQL injection, O(n²), edge cases": ("users.py", PYTHON_SAMPLE),
    "JavaScript · async bug, XSS": ("profile.js", JAVASCRIPT_SAMPLE),
}
