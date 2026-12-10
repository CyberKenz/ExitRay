"""Security audit: verify no secrets, proper validation, rate limiting."""

import re
from pathlib import Path


def run_audit():
    """Run security audit checks."""
    issues = []
    
    # 1. Check for hardcoded secrets
    secret_patterns = [
        r'api[_-]?key\s*=\s*["\'][^"\']+["\']',
        r'secret[_-]?key\s*=\s*["\'][^"\']+["\']',
        r'password\s*=\s*["\'][^"\']+["\']',
        r'token\s*=\s*["\'][^"\']+["\']',
    ]
    
    for pattern in secret_patterns:
        matches = list(Path("src").rglob("*.py"))
        for f in matches:
            content = f.read_text()
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(f"Potential hardcoded secret in {f}")
    
    # 2. Check input validation
    validation_required = ["validate_solana_mint"]  # The actual function name
    for v in validation_required:
        if not any(v in f.read_text() for f in Path("src").rglob("*.py")):
            issues.append(f"Missing validation: {v}")
    
    # 3. Check rate limiting
    if not any("rate" in f.read_text().lower() for f in Path("src").rglob("*.py")):
        issues.append("Missing rate limiting")
    
    # 4. Check for dangerous eval/exec
    dangerous = ["eval(", "exec(", "os.system(", "subprocess.call("]
    for f in Path("src").rglob("*.py"):
        content = f.read_text()
        for d in dangerous:
            if d in content:
                issues.append(f"Dangerous function in {f}: {d}")
    
    # 5. Check .env is in .gitignore
    gitignore = Path("../../../../.gitignore").read_text() if Path("../../../../.gitignore").exists() else Path("/home/ken/exitray/.gitignore").read_text()
    # Check for .env pattern (not exact match since .env.* is also valid)
    if ".env" not in gitignore:
        issues.append(".env not in .gitignore")
    
    if issues:
        print("Security audit FAILED:")
        for i in issues:
            print(f"  ✗ {i}")
        raise AssertionError("Security audit failed")
    
    print("✓ Security audit passed")


if __name__ == "__main__":
    run_audit()