import pytest


@pytest.fixture
def sample_python_code() -> str:
    return """def get_user(id):
    conn = sqlite3.connect("db.sqlite")
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM users WHERE id = {id}")
    return cursor.fetchone()
"""


@pytest.fixture
def sample_js_code() -> str:
    return """function fetchData() {
  return fetch("/api/users/" + userId).then(res => {
    return res.json();
  });
}
"""


@pytest.fixture
def sample_java_code() -> str:
    return """public class Hello {
    public static void main(String[] args) {
        System.out.println("Hello");
    }
}
"""
