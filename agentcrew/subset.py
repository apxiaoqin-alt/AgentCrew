"""Bounded interpreter for small Python functions from models and the editor.

Only the operations below are implemented. No source is compiled to bytecode,
no attribute lookup on user-chosen objects and no access to the host namespace.
Unsupported syntax is an execution error, never a successful check.
"""

from __future__ import annotations

import ast
import keyword
import math
import operator
import re
import weakref
from copy import deepcopy


class Unsupported(Exception):
    """This function cannot be checked by the restricted evaluator."""


_TYPES = {
    "bool": bool,
    "int": int,
    "str": str,
    "list": list,
    "tuple": tuple,
    "set": set,
    "dict": dict,
    "float": float,
}
_EXCEPTIONS = {
    "ValueError": ValueError,
    "TypeError": TypeError,
    "IndexError": IndexError,
    "KeyError": KeyError,
    "ZeroDivisionError": ZeroDivisionError,
}
_FUNCS = {
    "len": len,
    "range": range,
    "abs": abs,
    "sum": sum,
    "all": all,
    "any": any,
    "min": min,
    "max": max,
    "sorted": sorted,
    "isinstance": isinstance,
    "type": type,
    "enumerate": enumerate,
    "reversed": reversed,
    **_TYPES,
}
_METHODS = {
    str: {
        name: getattr(str, name)
        for name in (
            "strip",
            "title",
            "lower",
            "upper",
            "casefold",
            "split",
            "isalnum",
            "isalpha",
            "isdigit",
            "isspace",
            "startswith",
            "endswith",
            "count",
            "replace",
            "join",
        )
    },
    list: {
        "append": list.append,
        "extend": list.extend,
        "count": list.count,
        "pop": list.pop,
        "reverse": list.reverse,
        "sort": list.sort,
    },
    dict: {
        "get": dict.get,
        "keys": dict.keys,
        "values": dict.values,
        "items": dict.items,
    },
    set: {"add": set.add},
}
_OP = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Not: operator.not_,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
    ast.In: lambda x, y: x in y,
    ast.NotIn: lambda x, y: x not in y,
}
_NODES = (
    ast.Module,
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Expr,
    ast.Return,
    ast.Assign,
    ast.AnnAssign,
    ast.AugAssign,
    ast.If,
    ast.IfExp,
    ast.While,
    ast.For,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Raise,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.Subscript,
    ast.Slice,
    ast.Tuple,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.Compare,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.BinOp,
    ast.Call,
    ast.Attribute,
    ast.ListComp,
    ast.SetComp,
    ast.GeneratorExp,
    ast.comprehension,
    ast.Import,
    ast.alias,
    *_OP,
)
_METHOD_NAMES = {name for methods in _METHODS.values() for name in methods} | {
    "isqrt",
    "sqrt",
    "fromkeys",
}


def _annotation(node):
    """Annotations are metadata. Permit plain types without implicit evaluation."""
    if node is None:
        return
    if isinstance(node, ast.Name) and node.id in _TYPES:
        return
    if isinstance(node, ast.Constant) and (node.value is None or type(node.value) is str):
        return
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id in ("list", "tuple", "dict", "set")
    ):
        parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        for part in parts:
            _annotation(part)
        return
    raise Unsupported("Use simple built-in type annotations or omit them.")


def _control_flow(body, loops=0):
    for stmt in body:
        if isinstance(stmt, (ast.Break, ast.Continue)) and not loops:
            raise Unsupported("Loop control outside loop.")
        if isinstance(stmt, ast.Import):
            raise Unsupported("Place import math at module level.")
        if isinstance(stmt, (ast.For, ast.While, ast.If)):
            _control_flow(stmt.body, loops + (not isinstance(stmt, ast.If)))
            _control_flow(stmt.orelse, loops)


def _plain_binding(target):
    """A comprehension binds names locally before evaluating its first item."""
    if isinstance(target, ast.Name):
        return True
    return isinstance(target, (ast.Tuple, ast.List)) and all(
        _plain_binding(child) for child in target.elts
    )


def _check_encoding(source):
    # AST parsing receives Unicode. The editor exports UTF-8 bytes that Python
    # would decode differently if the program supplied another coding cookie.
    for line in source.replace("\r\n", "\n").replace("\r", "\n").split("\n", 2)[:2]:
        if line.strip(" \t\f") and not line.lstrip(" \t\f").startswith("#"):
            break
        match = re.match(r"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)", line, re.ASCII)
        if match:
            if match[1].lower().replace("_", "-") not in ("utf8", "utf-8", "utf-8-sig"):
                raise Unsupported("Use UTF-8 source. Remove the conflicting encoding declaration.")
            break


def check_tree(source: str, name: str) -> ast.FunctionDef:
    if type(source) is not str or not source or len(source) > 8000:
        raise Unsupported("Provide one function under 8,000 characters.")
    _check_encoding(source)
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise Unsupported(
            f"Invalid Python syntax near line {getattr(exc, 'lineno', '?')}."
        ) from exc
    body = tree.body[:]
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body.pop(0)
    if body and isinstance(body[0], ast.Import):
        body.pop(0)
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef) or body[0].name != name:
        raise Unsupported(f"Expected just one function named {name}.")
    fn = body[0]
    # Identifier normalization can turn fullwidth letters into a keyword.
    # Exported tests need a valid "from solution import <name>" statement.
    if keyword.iskeyword(fn.name):
        raise Unsupported("Choose a function name that is not a Python keyword.")
    if fn.name == "__debug__":
        raise Unsupported("Use a different function name. __debug__ is reserved.")
    if fn.name in _FUNCS or fn.name in _EXCEPTIONS or fn.name == "math":
        raise Unsupported("Choose a function name distinct from built-in operations.")
    a = fn.args
    if (
        len(a.args) != 1
        or a.posonlyargs
        or a.defaults
        or a.kwonlyargs
        or a.vararg
        or a.kwarg
        or fn.decorator_list
        or getattr(fn, "type_params", [])
    ):
        raise Unsupported("Use exactly one positional parameter, without decorators or defaults.")
    if a.args[0].arg == "__debug__":
        raise Unsupported("Use a different parameter name. __debug__ is reserved.")
    if a.args[0].arg in _FUNCS or a.args[0].arg in _EXCEPTIONS or a.args[0].arg == "math":
        raise Unsupported("Do not shadow built-in names.")
    # An iterative walk limits recursion before visiting annotations and nested statements.
    stack = [(tree, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 64:
            raise Unsupported("Expression nesting limit reached.")
        stack.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    _control_flow(fn.body)
    _annotation(fn.returns)
    _annotation(a.args[0].annotation)
    parents = {child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    for i, node in enumerate(ast.walk(tree)):
        if i > 600 or not isinstance(node, _NODES):
            raise Unsupported(f"Unsupported or excessive syntax: {type(node).__name__}.")
        if isinstance(node, ast.FunctionDef) and node is not fn:
            raise Unsupported("Nested functions are outside the supported subset.")
        if isinstance(node, ast.Import):
            if len(node.names) != 1 or node.names[0].name != "math" or node.names[0].asname:
                raise Unsupported("Only the 'import math' marker is allowed.")
        if isinstance(node, ast.AnnAssign):
            # CPython evaluates the base and index even without an assigned value.
            # Skipping those expressions can turn an IndexError into a false pass.
            if node.value is None and not isinstance(node.target, ast.Name):
                raise Unsupported(
                    f"Line {node.lineno}: an annotation without a value needs a simple "
                    "variable name. Assign the item or annotate the container instead."
                )
            _annotation(node.annotation)
        if isinstance(node, ast.AugAssign):
            target = node.target
            if not (
                isinstance(target, ast.Name)
                or isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and isinstance(target.slice, (ast.Name, ast.Constant))
            ):
                raise Unsupported("Use a simple augmented assignment.")
        if isinstance(node, ast.Call) and (
            isinstance(node.func, ast.Name)
            and node.func.id in ("enumerate", "reversed")
            or isinstance(node.func, ast.Attribute)
            and node.func.attr in ("keys", "values", "items")
        ):
            parent = parents[node]
            consumed = (
                isinstance(parent, (ast.For, ast.comprehension))
                and parent.iter is node
                or isinstance(parent, ast.Call)
                and len(parent.args) == 1
                and parent.args[0] is node
                and (
                    isinstance(parent.func, ast.Name)
                    and parent.func.id
                    in ("sum", "list", "set", "tuple", "dict", "sorted", "min", "max", "any", "all")
                    or isinstance(parent.func, ast.Attribute)
                    and parent.func.attr == "join"
                )
            )
            if not consumed:
                raise Unsupported(
                    "Consume iterators and dictionary views in a loop or a collection."
                )
        if isinstance(node, ast.GeneratorExp):
            consumer = parents.get(node)
            if not (
                isinstance(consumer, ast.Call)
                and len(consumer.args) == 1
                and consumer.args[0] is node
                and (
                    isinstance(consumer.func, ast.Name)
                    and consumer.func.id
                    in ("sum", "list", "set", "tuple", "sorted", "min", "max", "all", "any")
                    or isinstance(consumer.func, ast.Attribute)
                    and consumer.func.attr == "join"
                )
            ):
                raise Unsupported("Use a list comprehension for this expression.")
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Store)
            and (node.id in _FUNCS or node.id in _EXCEPTIONS or node.id == "math")
        ):
            raise Unsupported("Do not shadow built-in names.")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise Unsupported("Reserved name.")
        if isinstance(node, ast.Attribute) and not (
            isinstance(parents[node], ast.Call) and parents[node].func is node
        ):
            raise Unsupported("Methods must be called directly.")
        if isinstance(node, ast.Attribute) and node.attr not in _METHOD_NAMES:
            raise Unsupported(f"Unsupported attribute {node.attr[:36]}.")
        if isinstance(node, ast.Call):
            if node.keywords or not isinstance(node.func, (ast.Name, ast.Attribute)):
                raise Unsupported("Use direct calls with positional arguments.")
            if (
                isinstance(node.func, ast.Name)
                and node.func.id in _EXCEPTIONS
                and not isinstance(parents[node], ast.Raise)
            ):
                raise Unsupported("Exceptions are valid only after raise.")
            if isinstance(node.func, ast.Name) and node.func.id not in _FUNCS | _EXCEPTIONS:
                raise Unsupported(f"Unsupported call {node.func.id[:36]}. Use a loop instead.")
        if isinstance(node, ast.comprehension):
            if node.is_async:
                raise Unsupported("Asynchronous comprehensions are unsupported.")
            # A subscript target can read an as-yet unbound local in the same
            # destructuring assignment. Never substitute the outer value for it.
            if not _plain_binding(node.target):
                raise Unsupported(
                    f"Line {node.target.lineno}: use only names or unpacked names as "
                    "comprehension targets. Move item assignments into a regular for loop."
                )
        if isinstance(node, ast.Constant):
            check_value(node.value)
    return fn


def check_value(value):
    """Bound aggregate size including aliases, nested contents and integer width."""
    budget = 8192

    def walk(v, depth=0):
        nonlocal budget
        budget -= 1
        if depth > 8 or budget < 0:
            raise Unsupported("Value or nesting budget exceeded.")
        if type(v) is str:
            budget -= len(v)
            if len(v) > 2048 or budget < 0:
                raise Unsupported("String budget exceeded.")
            try:
                v.encode("utf-8")
            except UnicodeError as exc:
                raise Unsupported("Invalid Unicode.") from exc
        elif type(v) is int and v.bit_length() > 2048:
            raise Unsupported("Integer budget exceeded.")
        elif type(v) is float and not math.isfinite(v):
            raise Unsupported("Non-finite number.")
        elif type(v) in (list, dict, set, tuple, range):
            if (type(v) is range and abs(v.stop - v.start) // abs(v.step) > 512) or len(v) > 512:
                raise Unsupported("Collection budget exceeded.")
            for item in v:
                walk(item, depth + 1)
                if type(v) is dict:
                    walk(v[item], depth + 1)
        elif type(v) not in (bool, int, float, type(None)):
            raise Unsupported("Unsupported value type.")

    walk(value)
    return value


def stable_repr(value):
    """Order dictionaries and sets only when formatting outcomes, including nested ones."""
    if type(value) is dict:
        return (
            "{"
            + ", ".join(repr(k) + ": " + stable_repr(value[k]) for k in sorted(value, key=repr))
            + "}"
        )
    if type(value) is list:
        return "[" + ", ".join(map(stable_repr, value)) + "]"
    if type(value) is tuple:
        body = ", ".join(map(stable_repr, value))
        return "(" + body + (",)" if len(value) == 1 else ")")
    if type(value) is set:
        return "{" + ", ".join(sorted(map(stable_repr, value))) + "}" if value else "set()"
    return repr(value)


def _ordered_pairs(pairs):
    """dict(iterable) consumes an inner pair as an ordered sequence as well."""
    for pair in pairs:
        if type(pair) is set and len(pair) == 2:
            raise Unsupported("A set has no key/value order. Use an explicit pair for dict().")
        yield pair


def _has_unordered(value):
    if type(value) is set:
        return len(value) > 1
    if type(value) in (tuple, list):
        return any(_has_unordered(x) for x in value)
    if type(value) is dict:
        return any(_has_unordered(x) for x in value.values())
    return False


class _Control(Exception):
    def __init__(self, kind, value=None):
        self.kind, self.value = kind, value


class Machine:
    def __init__(self, fn):
        self.fn = fn
        self.scope = {}
        self.left = 35000
        self.math = False

    def step(self):
        self.left -= 1
        if self.left < 0:
            raise Unsupported("Operation budget exceeded.")

    def run(self, arg):
        """Check that observed set consumption cannot change this result across sampled orders."""
        check_value(arg)
        self._span = 0
        result, error = self._attempt(arg, "native")

        def verify(order):
            alternate, other = self._attempt(arg, order)
            if type(error) is not type(other) or stable_repr(result) != stable_repr(alternate):
                raise Unsupported("Result depends on set iteration order. Use sorted() first.")

        if self._span > 1:
            distinct = self._distinct
            for order in ("forward", "reverse", "rotate"):
                if order == "rotate" and self._span == 2:
                    continue
                verify(order)
                distinct = max(distinct, self._distinct)
            # A shared direction silently sorts two independent sets into agreement.
            # Index bits separate every pair in both directions in O(log n) passes.
            for bit in range((distinct - 1).bit_length()):
                verify((1 << bit, False))
                verify((1 << bit, True))
        if error is not None:
            raise error
        return result

    def _attempt(self, arg, order):
        self._order = order
        self._set_ids = {}
        self._distinct = 0
        self.left = 35000
        self.scope = {self.fn.args.args[0].arg: deepcopy(arg)}
        try:
            self.block(self.fn.body)
        except _Control as control:
            if control.kind != "return":
                raise Unsupported("Loop control outside loop.") from None
            return check_value(control.value), None
        except (TypeError, ValueError, LookupError, ArithmeticError) as exc:
            return None, exc
        return None, None

    def _sequence(self, value):
        if type(value) is not set or len(value) < 2:
            return value
        self._span = max(self._span, len(value))
        # An alias is still the same set. A new set can reuse an old address,
        # so check the weak reference rather than keeping temporary sets alive.
        entry = self._set_ids.get(id(value))
        if entry is None or entry[0]() is not value:
            entry = self._set_ids[id(value)] = (weakref.ref(value), self._distinct)
            self._distinct += 1
        if self._order == "native":
            items = list(value)
        else:
            reverse = self._order == "reverse"
            if isinstance(self._order, tuple):
                mask, flip = self._order
                reverse = bool(entry[1] & mask) != flip
            items = sorted(value, key=stable_repr, reverse=reverse)
            if self._order == "rotate":
                items = items[1:] + items[:1]

        def consume():
            for item in items:
                yield item
                if len(value) != len(items):
                    raise Unsupported("Do not resize a set during iteration.")

        return consume()

    def store(self, target, value):
        check_value(value)
        if isinstance(target, ast.Name):
            if target.id in _FUNCS or target.id in _EXCEPTIONS or target.id == "math":
                raise Unsupported("Do not shadow built-in names.")
            self.scope[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            # Read this entire level before any write aliases a later element.
            parts = tuple(self._sequence(value))
            if len(target.elts) != len(parts):
                raise ValueError("Wrong number of values to unpack.")
            for sub, part in zip(target.elts, parts, strict=True):
                self.store(sub, part)
        elif isinstance(target, ast.Subscript):
            obj = self.expr(target.value)
            if type(obj) not in (dict, list) or isinstance(target.slice, ast.Slice):
                raise Unsupported("Unsupported assignment.")
            obj[self.expr(target.slice)] = value
            check_value(obj)
        else:
            raise Unsupported("Unsupported assignment target.")

    def block(self, body):
        for node in body:
            self.step()
            ev = self.expr
            if isinstance(node, ast.Return):
                raise _Control("return", ev(node.value))
            elif isinstance(node, ast.Raise):
                error = node.exc
                args = []
                if isinstance(error, ast.Call):
                    args = [ev(a) for a in error.args]
                    error = error.func
                if not isinstance(error, ast.Name) or error.id not in _EXCEPTIONS or node.cause:
                    raise Unsupported("Use a standard input exception.")
                raise _EXCEPTIONS[error.id](*args)
            elif isinstance(node, ast.Expr):
                ev(node.value)
            elif isinstance(node, ast.Assign):
                value = ev(node.value)
                for target in node.targets:
                    self.store(target, value)
            elif isinstance(node, ast.AnnAssign):
                if node.value is not None:
                    self.store(node.target, ev(node.value))
            elif isinstance(node, ast.AugAssign):
                left, right = ev(node.target), ev(node.value)
                if type(left) is list and isinstance(node.op, ast.Add):
                    left.extend(self._sequence(right))
                    self.store(node.target, left)
                elif type(left) is list and isinstance(node.op, ast.Mult):
                    left[:] = self.binary(node.op, left, right)
                    self.store(node.target, left)
                elif type(left) is set and isinstance(node.op, ast.Sub):
                    # Set difference updates the shared object. Ordinary subtraction
                    # creates a copy and would leave other references unchanged.
                    self.store(node.target, operator.isub(left, right))
                else:
                    self.store(node.target, self.binary(node.op, left, right))
            elif isinstance(node, ast.If):
                self.block(node.body if ev(node.test) else node.orelse)
            elif isinstance(node, (ast.For, ast.While)):
                it = iter(self._sequence(ev(node.iter))) if isinstance(node, ast.For) else None
                while True:
                    self.step()
                    if it is not None:
                        try:
                            item = next(it)
                        except StopIteration:
                            self.block(node.orelse)
                            break
                        self.store(node.target, item)
                    elif not ev(node.test):
                        self.block(node.orelse)
                        break
                    try:
                        self.block(node.body)
                    except _Control as ctl:
                        if ctl.kind == "break":
                            break
                        if ctl.kind != "continue":
                            raise
            elif isinstance(node, ast.Break):
                raise _Control("break")
            elif isinstance(node, ast.Continue):
                raise _Control("continue")
            elif not isinstance(node, (ast.Pass, ast.Import)):
                raise Unsupported("Unsupported statement.")

    @staticmethod
    def binary(op, a, b):
        if isinstance(op, ast.Pow) and (type(b) not in (float, int) or abs(b) > 8):
            raise Unsupported("Power is too large.")
        if isinstance(op, ast.Mod) and type(a) is str:
            raise Unsupported("String formatting is unsupported.")
        if isinstance(op, ast.Mult):
            for seq, count in ((a, b), (b, a)):
                if type(seq) in (tuple, list, str) and type(count) is int and abs(count) > 512:
                    raise Unsupported("Repetition is too large.")
        return check_value(_OP[type(op)](a, b))

    def call(self, node):
        fn = node.func
        if isinstance(fn, ast.Name):
            if fn.id not in _FUNCS or fn.id in self.scope:
                raise Unsupported("Unsupported function call.")
            args = [self.expr(a) for a in node.args]
            if fn.id == "type":
                if len(args) != 1:
                    raise Unsupported("Use type(x) only.")
                return type(args[0])
            if (
                fn.id in ("list", "tuple", "dict", "set", "str", "int", "float", "bool")
                and len(args) > 1
            ):
                raise Unsupported("Use one argument for conversion.")
            if fn.id == "str" and args and _has_unordered(args[0]):
                raise Unsupported("Sort sets before converting them to text.")
            if args and (
                fn.id in ("list", "tuple", "dict", "enumerate", "sum", "any", "all")
                or (fn.id in ("min", "max") and len(args) == 1)
            ):
                args[0] = self._sequence(args[0])
            if fn.id == "dict" and args and type(args[0]) is not dict:
                # Preserve short circuiting when an earlier pair is already invalid.
                args[0] = _ordered_pairs(args[0])
            if fn.id in ("enumerate", "reversed"):
                return _FUNCS[fn.id](*args)  # check_tree guarantees immediate consumption
            return check_value(_FUNCS[fn.id](*args))
        owner, method = fn.value, fn.attr
        if isinstance(owner, ast.Name) and owner.id == "math" and method in ("isqrt", "sqrt"):
            if not self.math:
                raise Unsupported("Add import math before using math functions.")
            return check_value(
                {"isqrt": math.isqrt, "sqrt": math.sqrt}[method](*[self.expr(a) for a in node.args])
            )
        if isinstance(owner, ast.Name) and owner.id == "dict" and method == "fromkeys":
            args = [self.expr(a) for a in node.args]
            if args:
                args[0] = self._sequence(args[0])
            return check_value(dict.fromkeys(*args))
        obj = self.expr(owner)
        operation = _METHODS.get(type(obj), {}).get(method)
        if operation is None:
            raise Unsupported(f"Unsupported method {method}.")
        args = [self.expr(a) for a in node.args]
        if method in {"join", "replace"} and any(type(a) is str and len(a) > 256 for a in args):
            raise Unsupported("Large string operation.")
        if method in ("extend", "join") and args:
            args[0] = self._sequence(args[0])
        result = operation(obj, *args)
        check_value(obj)
        if method in ("keys", "values", "items"):
            return result  # consumed directly, preserve view semantics
        return check_value(result)

    def _generate(self, node, source):
        """Lazily evaluate a single immediate-consumer generator with its own loop scope."""
        clause = node.generators[0]
        local = self.scope.copy()
        for value in source:
            previous = self.scope
            self.scope = local
            try:
                self.store(clause.target, value)
                if not all(self.expr(cond) for cond in clause.ifs):
                    continue
                result = check_value(self.expr(node.elt))
            finally:
                self.scope = previous
            yield result

    def expr(self, node):
        self.step()
        ev = self.expr
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in self.scope:
                return check_value(self.scope[node.id])
            if node.id in _TYPES:
                return _TYPES[node.id]
            raise Unsupported(f"Unknown variable {node.id[:36]}.")
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            # In the supported CPython versions a large literal is built incrementally.
            if isinstance(node, ast.Set) and len(node.elts) > 30:
                result = set()
                for item in node.elts:
                    result.add(ev(item))
                return check_value(result)
            items = [ev(n) for n in node.elts]
            if isinstance(node, ast.Tuple) and all(type(x) is type for x in items):
                return tuple(items)
            return check_value({ast.Tuple: tuple, ast.List: list, ast.Set: set}[type(node)](items))
        if isinstance(node, ast.Dict) and None not in node.keys:
            # For a small literal CPython evaluates all expressions before the
            # first key is hashed. A dict comprehension would hash too early.
            pairs = zip(node.keys, node.values, strict=True)
            if len(node.keys) <= 15:
                entries = [(ev(k), ev(v)) for k, v in pairs]
                return check_value(dict(entries))
            mapping = {}
            for key, value in pairs:
                k = ev(key)
                mapping[k] = ev(value)
            return check_value(mapping)
        if isinstance(node, ast.Subscript):
            return check_value(ev(node.value)[ev(node.slice)])
        if isinstance(node, ast.Slice):
            return slice(ev(node.lower), ev(node.upper), ev(node.step))
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.BinOp):
            return self.binary(node.op, ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp):
            return check_value(_OP[type(node.op)](ev(node.operand)))
        if isinstance(node, ast.IfExp):
            return ev(node.body) if ev(node.test) else ev(node.orelse)
        if isinstance(node, ast.BoolOp):
            for n in node.values:
                value = ev(n)
                if bool(value) == isinstance(node.op, ast.Or):
                    break
            return value
        if isinstance(node, ast.Compare):
            a = ev(node.left)
            for op, cmp in zip(node.ops, node.comparators, strict=True):
                b = ev(cmp)
                if (
                    isinstance(op, (ast.Is, ast.IsNot))
                    and type(a) is type(b)
                    and type(a) in (str, int, float, tuple)
                ):
                    raise Unsupported(
                        "Use == or != for values. Scalar identity depends on interning."
                    )
                if not _OP[type(op)](a, b):
                    return False
                a = b
            return True
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            if len(node.generators) != 1:
                raise Unsupported("Use a single comprehension loop.")
            g = node.generators[0]
            if isinstance(node, ast.GeneratorExp):
                # Only a small list of direct consumers can reach this branch.
                # In particular all/any must stop before a later element raises.
                return self._generate(node, iter(self._sequence(ev(g.iter))))
            # Python evaluates the outermost iterable in the enclosing scope.
            iterable = self._sequence(ev(g.iter))
            saved = self.scope
            self.scope = saved.copy()
            try:
                # A set comprehension hashes each element immediately. A later
                # iteration must not conceal an earlier unhashable value.
                out = set() if isinstance(node, ast.SetComp) else []
                insert = out.add if isinstance(node, ast.SetComp) else out.append
                for value in iterable:
                    self.store(g.target, value)
                    if all(ev(cond) for cond in g.ifs):
                        insert(ev(node.elt))
                        check_value(out)
                return out
            finally:
                self.scope = saved
        raise Unsupported("Unsupported expression.")
