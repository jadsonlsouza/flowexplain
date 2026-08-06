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

    if (type === 'flow') {
      const result = await parseFlowTree(pyodide, payload.code || '');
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
import ast, builtins, json

code = student_code
try:
    tree = ast.parse(code)
    calls = []
    call_counts = {}
    ast_nodes = []
    ast_node_counts = {}
    operators = []
    operator_counts = {}
    comparisons = []
    comparison_counts = {}
    comparison_constants = []
    accumulations = []
    accumulation_counts = {}
    print_strings = []
    assigned_names = set()
    loaded_names = set()
    assignments = 0

    def add_count(target, key):
        target[key] = target.get(key, 0) + 1

    def name_ids(value):
        return {child.id for child in ast.walk(value) if isinstance(child, ast.Name)}

    def constant_text(value):
        if isinstance(value, ast.Constant) and isinstance(value.value, (str, int, float, bool)):
            return str(value.value)
        return None

    for node in ast.walk(tree):
        node_name = type(node).__name__
        ast_nodes.append(node_name)
        add_count(ast_node_counts, node_name)
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                assigned_names.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded_names.add(node.id)
        if isinstance(node, ast.Call):
            call_name = None
            if isinstance(node.func, ast.Name):
                call_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                call_name = node.func.attr
            if call_name:
                calls.append(call_name)
                add_count(call_counts, call_name)
                if call_name == "print":
                    for arg in node.args:
                        text = constant_text(arg)
                        if isinstance(text, str):
                            print_strings.append(text)
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            assignments += 1
        if isinstance(node, ast.AugAssign):
            operator_name = type(node.op).__name__
            operators.append(operator_name)
            add_count(operator_counts, operator_name)
            if isinstance(node.target, ast.Name):
                accumulations.append(node.target.id)
                add_count(accumulation_counts, node.target.id)
            if type(node.op).__name__ == "Add":
                operators.append("+=")
                operators.append("+")
                add_count(operator_counts, "+=")
                add_count(operator_counts, "+")
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.BinOp):
            value_names = name_ids(node.value)
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in value_names:
                    accumulations.append(target.id)
                    add_count(accumulation_counts, target.id)
        if isinstance(node, ast.BinOp):
            operator_name = type(node.op).__name__
            operators.append(operator_name)
            add_count(operator_counts, operator_name)
            if operator_name == "Add":
                operators.append("+")
                add_count(operator_counts, "+")
        if isinstance(node, ast.Compare):
            for op in node.ops:
                comparison_name = type(op).__name__
                comparisons.append(comparison_name)
                add_count(comparison_counts, comparison_name)
            for value in [node.left, *node.comparators]:
                text = constant_text(value)
                if text is not None:
                    comparison_constants.append(text)

    builtin_names = set(dir(builtins))
    unresolved_names = sorted(loaded_names - assigned_names - builtin_names)

    analysis_json = json.dumps({
        "syntaxOk": True,
        "calls": sorted(set(calls)),
        "callCounts": call_counts,
        "astNodes": sorted(set(ast_nodes)),
        "astNodeCounts": ast_node_counts,
        "operators": sorted(set(operators)),
        "operatorCounts": operator_counts,
        "comparisons": sorted(set(comparisons)),
        "comparisonCounts": comparison_counts,
        "comparisonConstants": sorted(set(comparison_constants)),
        "accumulations": sorted(set(accumulations)),
        "accumulationCounts": accumulation_counts,
        "printStrings": print_strings,
        "unresolvedNames": unresolved_names,
        "assignments": assignments
    })
except SyntaxError as exc:
    analysis_json = json.dumps({"syntaxOk": False, "error": f"{exc.msg} na linha {exc.lineno}"})
`);
  return JSON.parse(pyodide.globals.get('analysis_json'));
}

async function parseFlowTree(pyodide, code) {
  pyodide.globals.set('student_code', code);
  pyodide.runPython(`
import ast, json

code = student_code
try:
    tree = ast.parse(code)

    def serialize_node(value):
        if isinstance(value, ast.AST):
            return {
                "type": type(value).__name__,
                "lineno": getattr(value, "lineno", None),
                "endLineno": getattr(value, "end_lineno", None),
                "fields": {name: serialize_node(child) for name, child in ast.iter_fields(value)},
            }
        if isinstance(value, list):
            return [serialize_node(item) for item in value]
        return value if isinstance(value, (str, int, float, bool)) or value is None else str(value)

    flow_json = json.dumps({"syntaxOk": True, "tree": serialize_node(tree)})
except SyntaxError as exc:
    flow_json = json.dumps({"syntaxOk": False, "error": f"{exc.msg} na linha {exc.lineno}"})
`);
  return JSON.parse(pyodide.globals.get('flow_json'));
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
