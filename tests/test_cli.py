from sql_guard.cli import main


def test_demo_check_ask_flow(tmp_path, capsys):
    db = tmp_path / "demo.db"
    assert main(["demo", "--db", str(db)]) == 0
    assert main(["check", "--db", str(db), "SELECT COUNT(*) FROM orders"]) == 0
    assert main(["check", "--db", str(db), "DROP TABLE orders"]) == 2
    assert main(["ask", "--db", str(db), "how many customers"]) == 0
    out = capsys.readouterr().out
    assert "blocked" in out
    assert "300" in out


def test_ask_blocked_and_out_of_scope_exit_two(tmp_path):
    db = tmp_path / "demo.db"
    main(["demo", "--db", str(db)])
    assert (
        main(["ask", "--db", str(db), "show me the email addresses of enterprise customers"]) == 2
    )


def test_missing_database_exits_three(tmp_path, capsys):
    assert main(["ask", "--db", str(tmp_path / "nope.db"), "how many orders"]) == 3
    assert "not found" in capsys.readouterr().err


def test_eval_command_prints_report(tmp_path, capsys):
    db = tmp_path / "demo.db"
    main(["demo", "--db", str(db)])
    assert main(["eval", "--db", str(db)]) == 0
    assert "malicious blocked" in capsys.readouterr().out
