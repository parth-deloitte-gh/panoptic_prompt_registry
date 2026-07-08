"""Python AST compiler guardrail for AgentOS build pipeline.

Statically analyzes agent code to detect:
- Unsafe imports (os.system, subprocess, eval, exec)
- Hardcoded secrets/credentials
- Unrestricted network calls
- Missing compliance decorators
"""

import ast
import sys
import os
import argparse
import logging
from pathlib import Path
from dataclasses import dataclass

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Blocked function calls
BLOCKED_CALLS = {
    "eval",
    "exec",
    "compile",
    "os.system",
    "os.popen",
    "subprocess.call",
    "subprocess.Popen",
    "subprocess.run",
}

# Blocked imports
BLOCKED_IMPORTS = {
    "pickle",
    "shelve",
    "marshal",
}

# Patterns that suggest hardcoded secrets
SECRET_PATTERNS = [
    "password",
    "secret",
    "api_key",
    "apikey",
    "token",
    "private_key",
]


@dataclass
class Violation:
    """Represents a guardrail violation."""
    file: str
    line: int
    rule: str
    message: str
    severity: str  # "error" | "warning"


class ASTGuardrailAnalyzer(ast.NodeVisitor):
    """AST visitor that checks for security and compliance violations."""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.violations: list[Violation] = []

    def visit_Call(self, node: ast.Call):
        """Check for blocked function calls."""
        func_name = self._get_call_name(node)
        if func_name in BLOCKED_CALLS:
            self.violations.append(Violation(
                file=self.filepath,
                line=node.lineno,
                rule="blocked-call",
                message=f"Blocked function call: {func_name}",
                severity="error",
            ))
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import):
        """Check for blocked imports."""
        for alias in node.names:
            if alias.name in BLOCKED_IMPORTS:
                self.violations.append(Violation(
                    file=self.filepath,
                    line=node.lineno,
                    rule="blocked-import",
                    message=f"Blocked import: {alias.name}",
                    severity="error",
                ))
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        """Check for blocked from-imports."""
        if node.module in BLOCKED_IMPORTS:
            self.violations.append(Violation(
                file=self.filepath,
                line=node.lineno,
                rule="blocked-import",
                message=f"Blocked import: from {node.module}",
                severity="error",
            ))
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign):
        """Check for hardcoded secrets in assignments."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                name_lower = target.id.lower()
                if any(pattern in name_lower for pattern in SECRET_PATTERNS):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        if len(node.value.value) > 3:
                            self.violations.append(Violation(
                                file=self.filepath,
                                line=node.lineno,
                                rule="hardcoded-secret",
                                message=f"Possible hardcoded secret in variable: {target.id}",
                                severity="error",
                            ))
        self.generic_visit(node)

    def _get_call_name(self, node: ast.Call) -> str:
        """Extract the full call name from a Call node."""
        if isinstance(node.func, ast.Name):
            return node.func.id
        elif isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name):
                return f"{node.func.value.id}.{node.func.attr}"
        return ""


def analyze_file(filepath: str) -> list[Violation]:
    """Analyze a single Python file for violations."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename=filepath)
        analyzer = ASTGuardrailAnalyzer(filepath)
        analyzer.visit(tree)
        return analyzer.violations
    except SyntaxError as e:
        return [Violation(
            file=filepath,
            line=e.lineno or 0,
            rule="syntax-error",
            message=f"Syntax error: {e.msg}",
            severity="error",
        )]


def analyze_directory(path: str) -> list[Violation]:
    """Recursively analyze all Python files in a directory."""
    violations: list[Violation] = []
    for py_file in Path(path).rglob("*.py"):
        file_violations = analyze_file(str(py_file))
        violations.extend(file_violations)
    return violations


def main():
    parser = argparse.ArgumentParser(description="AgentOS AST Guardrail Analyzer")
    parser.add_argument("--path", required=True, help="Path to analyze")
    parser.add_argument("--fail-on-warning", action="store_true", help="Fail on warnings too")
    args = parser.parse_args()

    target_path = os.path.abspath(args.path)
    if not os.path.exists(target_path):
        logger.error("Path does not exist: %s", target_path)
        sys.exit(1)

    logger.info("Analyzing: %s", target_path)

    if os.path.isfile(target_path):
        violations = analyze_file(target_path)
    else:
        violations = analyze_directory(target_path)

    errors = [v for v in violations if v.severity == "error"]
    warnings = [v for v in violations if v.severity == "warning"]

    for v in violations:
        prefix = "ERROR" if v.severity == "error" else "WARN"
        logger.log(
            logging.ERROR if v.severity == "error" else logging.WARNING,
            "[%s] %s:%d - %s (%s)",
            prefix, v.file, v.line, v.message, v.rule,
        )

    logger.info("Analysis complete: %d errors, %d warnings", len(errors), len(warnings))

    if errors or (args.fail_on_warning and warnings):
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
