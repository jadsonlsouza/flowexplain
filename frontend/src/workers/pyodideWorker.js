let pyodidePromise;

const getPyodide = async () => {
  if (!pyodidePromise) {
    importScripts('https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js');
    pyodidePromise = loadPyodide();
  }

  return pyodidePromise;
};

self.addEventListener('message', async (event) => {
  const { requestId, type, payload = {} } = event.data;

  try {
    const pyodide = await getPyodide();

    if (type === 'analyze') {
      const result = await analyze(pyodide, payload.code || '');
      self.postMessage({ requestId, ok: true, result });
      return;
    }

    if (type === 'run') {
      const result = await run(pyodide, payload.code || '', payload.stdin || '');
      self.postMessage({ requestId, ok: true, result });
      return;
    }

    self.postMessage({ requestId, ok: false, error: `Unknown worker action: ${type}` });
  } catch (err) {
    self.postMessage({ requestId, ok: false, error: err.message || String(err) });
  }
});

async function analyze(pyodide, code) {
  pyodide.globals.set('student_code', code);
  pyodide.runPython(`
import ast, json

code = student_code
try:
    tree = ast.parse(code)
    calls = []
    ast_nodes = []
    operators = []
    comparisons = []
    assignments = 0

    for node in ast.walk(tree):
        ast_nodes.append(type(node).__name__)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            assignments += 1
        if isinstance(node, ast.AugAssign):
            operators.append(type(node.op).__name__)
            if type(node.op).__name__ == "Add":
                operators.append("+=")
        if isinstance(node, ast.Compare):
            comparisons.extend(type(op).__name__ for op in node.ops)

    analysis_json = json.dumps({
        "syntaxOk": True,
        "calls": sorted(set(calls)),
        "astNodes": sorted(set(ast_nodes)),
        "operators": sorted(set(operators)),
        "comparisons": sorted(set(comparisons)),
        "assignments": assignments
    })
except SyntaxError as exc:
    analysis_json = json.dumps({"syntaxOk": False, "error": f"{exc.msg} na linha {exc.lineno}"})
`);
  return JSON.parse(pyodide.globals.get('analysis_json'));
}

async function run(pyodide, code, stdin) {
  pyodide.globals.set('student_code', code);
  pyodide.globals.set('student_stdin', stdin);
  pyodide.runPython(`
import builtins, io, json, sys, traceback

code = student_code
stdin_lines = iter(str(student_stdin).splitlines())
stdout = io.StringIO()
stderr = ""
old_stdout = sys.stdout
old_input = builtins.input

def fake_input(prompt=""):
    try:
        return next(stdin_lines)
    except StopIteration:
        raise EOFError("Sem entrada suficiente para input()")

try:
    sys.stdout = stdout
    builtins.input = fake_input
    exec(compile(code, "<student>", "exec"), {})
except Exception:
    stderr = traceback.format_exc()
finally:
    sys.stdout = old_stdout
    builtins.input = old_input

run_json = json.dumps({"stdout": stdout.getvalue(), "stderr": stderr, "timedOut": False})
`);
  return JSON.parse(pyodide.globals.get('run_json'));
}
