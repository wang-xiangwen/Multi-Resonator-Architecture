from __future__ import annotations
import re
from dataclasses import dataclass
from mrdc.errors import StructuralValidationError
from mrdc.compile import (
    ORIGINAL_SWAP_LABEL,
    QASM_CX_ALIASES,
    QASM_STDGATES_INCLUDE,
    QASM_SUPPORTED_GATES,
    QASM_VERSION,
)
from mrdc.compile import LogicalCircuitData, LogicalOpData


def _sve(rule_id, detail, type_name="QasmProgram"):
    return StructuralValidationError(
        type_name=type_name,
        rule_id=rule_id,
        detail=detail,
    )


_SUPPORTED_ARITY = {label: arity for label, arity in QASM_SUPPORTED_GATES}
_FRAME_CLASS = ("t", "tdg", "s", "sdg", "p", "rz", "u1")
_ROTATION_CLASS = ("rx", "ry", "r", "prx", "u", "u2", "u3", "rzz", "rxx", "ryy")
_CLASSICAL_TOKENS = frozenset({
    "creg", "qreg", "int", "float", "if", "for", "while", "return", "let",
    "const", "input", "output", "array", "bool", "uint", "angle",
    "duration", "stretch", "box", "delay", "pragma", "defcal", "extern",
    "complex", "switch", "case", "end", "break", "continue",
})
_RESERVED_GATE_NAMES = frozenset({
    "gate", "def", "measure", "barrier", "reset", "qubit", "bit", "include",
    "OPENQASM",
})
_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_LINE_COMMENT = re.compile(r"//[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_IDENT_RE = re.compile(rf"^{_IDENT}$")
_IDENT_TOKEN_RE = re.compile(_IDENT)
_ATOM_RE = re.compile(rf"^(?:{_IDENT}|[0-9]+(?:\.[0-9]*)?)$")
_FIRST_TOKEN_RE = re.compile(rf"^({_IDENT})")
_HEADER_RE = re.compile(r"^OPENQASM\s+([0-9]+(?:\.[0-9]+)?)$")
_INCLUDE_RE = re.compile(r'^include\s+"([^"]*)"$')
_QUBIT_DECL_RE = re.compile(rf"^qubit\s*\[\s*([0-9]+)\s*\]\s*({_IDENT})$")
_QUBIT_SINGLE_RE = re.compile(rf"^qubit\s+({_IDENT})$")
_BIT_DECL_RE = re.compile(rf"^bit\s*\[\s*([0-9]+)\s*\]\s*({_IDENT})$")
_BIT_SINGLE_RE = re.compile(rf"^bit\s+({_IDENT})$")
_INDEXED_RE = re.compile(rf"^({_IDENT})\s*\[\s*([0-9]+)\s*\]$")
_GATE_DECL_RE = re.compile(rf"^gate\s+({_IDENT})\b(.*)$", re.S)
_MEASURE_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])measure(?![A-Za-z0-9_])")
_MEASURE_ASSIGN_RE = re.compile(
    rf"^({_IDENT}(?:\s*\[\s*[0-9]+\s*\])?)\s*=\s*measure\s+"
    rf"({_IDENT}(?:\s*\[\s*[0-9]+\s*\])?)$",
    re.S,
)


@dataclass(frozen=True)
class QasmOp:
    """One admitted primitive operation, after elaboration and flattening.

    ``label`` is the canonical external spelling (``cx`` for both ``cx``
    and the built-in ``CX``); ``operands`` are plain ``int`` CANONICAL FLAT
    indices produced by the §8.4.1 register flattening, in written order.
    Deeply immutable, never serialized, never hashed.

    A value of this type exists only after the B-1P closure step accepted
    the operation, so no ``QasmOp`` ever carries a parameter and no
    ``QasmOp`` ever names an unsupported primitive.
    """

    label: str
    operands: tuple

    def __init__(self, label, operands):
        object.__setattr__(self, "label", label)
        object.__setattr__(self, "operands", tuple(operands))


@dataclass(frozen=True)
class QasmProgram:
    """Parsed retained quantum body with explicit register-to-flat-qubit identity.
    
    n_qubits is total declared width, including unused qubits. registers preserves
    source declaration order; qubit_map is ascending by flat index. ops preserves
    written quantum order after terminal readout projection. Not canonical state.
    """

    n_qubits: int
    registers: tuple
    qubit_map: tuple
    ops: tuple

    def __init__(self, n_qubits, registers, qubit_map, ops):
        object.__setattr__(self, "n_qubits", n_qubits)
        object.__setattr__(self, "registers", tuple(registers))
        object.__setattr__(self, "qubit_map", tuple(qubit_map))
        object.__setattr__(self, "ops", tuple(ops))


@dataclass(frozen=True)
class _GateDecl:
    """One user-defined ``gate`` declaration, kept exactly as written.

    Internal to elaboration: never returned, never serialized, never
    hashed. ``body`` holds ``(label, params, operands)`` triples in
    declared order, with ``operands`` naming FORMAL qubits only.
    """

    name: str
    params: tuple
    qubits: tuple
    body: tuple

    def __init__(self, name, params, qubits, body):
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "params", tuple(params))
        object.__setattr__(self, "qubits", tuple(qubits))
        object.__setattr__(self, "body", tuple(body))


def _statements(text):
    """Split into statements, comments removed.

    A statement ends at a ``;`` outside any brace, OR at the ``}`` that
    closes a top-level block. The second rule is what keeps a whole
    ``gate`` declaration together as ONE statement even though OpenQASM
    writes no ``;`` after its closing brace, and it does the same for the
    ``def``/``if``/``for`` blocks that are refused as units rather than
    mis-split into fragments that would produce a confusing error.
    """
    stripped = _BLOCK_COMMENT.sub(" ", text)
    stripped = _LINE_COMMENT.sub("", stripped)
    out = []
    current = []
    depth = 0
    for ch in stripped:
        if ch == "{":
            depth += 1
            current.append(ch)
            continue
        if ch == "}":
            depth -= 1
            if depth < 0:
                raise _sve("M9-QASM-SYNTAX", "unbalanced '}' in program text")
            current.append(ch)
            if depth == 0:
                statement = "".join(current).strip()
                if statement:
                    out.append(statement)
                current = []
            continue
        if ch == ";" and depth == 0:
            statement = "".join(current).strip()
            if statement:
                out.append(statement)
            current = []
            continue
        current.append(ch)
    if depth != 0:
        raise _sve("M9-QASM-SYNTAX", "unbalanced '{' in program text")
    tail = "".join(current).strip()
    if tail:
        raise _sve(
            "M9-QASM-SYNTAX",
            f"trailing text is not terminated by ';': {tail[:60]!r}",
        )
    return out


def _split_top(text):
    """Split on commas at paren/bracket depth 0. Never evaluates anything."""
    if not text.strip():
        return ()
    out = []
    current = []
    depth = 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(current).strip())
            current = []
            continue
        current.append(ch)
    out.append("".join(current).strip())
    return tuple(out)


def _match_paren(text, start):
    """Index of the ``)`` matching the ``(`` at ``start``, or ``-1``."""
    depth = 0
    for position in range(start, len(text)):
        if text[position] == "(":
            depth += 1
        elif text[position] == ")":
            depth -= 1
            if depth == 0:
                return position
    return -1


def _first_token(statement):
    match = _FIRST_TOKEN_RE.match(statement)
    return match.group(1) if match is not None else None


def _parse_operand_token(token, label):
    """One operand reference: ``("indexed", name, i)`` or ``("name", n)``."""
    token = token.strip()
    match = _INDEXED_RE.match(token)
    if match is not None:
        return ("indexed", match.group(1), int(match.group(2)))
    if _IDENT_RE.match(token):
        return ("name", token)
    if "[" in token or "]" in token:
        raise _sve(
            "M9-QASM-OPERANDS",
            f"{label}: operand {token!r} is not a statically indexed qubit. "
            "Dynamic indices, slices and ranges are outside the accepted "
            "grammar, because an operand without a unique canonical target "
            "cannot be flattened deterministically (M8o-D014 (C))",
        )
    raise _sve(
        "M9-QASM-OPERANDS",
        f"{label}: operand {token!r} is not a valid qubit reference",
    )


def _parse_call(statement, context):
    """``name [(params)] operands`` -> ``(label, params, operand_tokens)``.

    Parameter expressions are captured as EXACT SOURCE TEXT and are never
    parsed as numbers, folded, or evaluated.
    """
    match = _FIRST_TOKEN_RE.match(statement)
    if match is None:
        raise _sve(
            "M9-QASM-SYNTAX",
            f"statement {statement[:60]!r} is not a recognised construct "
            "of the frozen subset",
        )
    label = match.group(1)
    rest = statement[match.end():].strip()
    params = ()
    if rest.startswith("("):
        close = _match_paren(rest, 0)
        if close < 0:
            raise _sve(
                "M9-QASM-SYNTAX",
                f"{context}: unbalanced '(' in the parameter list of "
                f"{label!r}",
            )
        params = _split_top(rest[1:close])
        rest = rest[close + 1:].strip()
    if not rest:
        raise _sve(
            "M9-QASM-OPERANDS",
            f"{context}: {label!r} is invoked with no qubit operands",
        )
    operands = tuple(
        _parse_operand_token(token, label) for token in _split_top(rest)
    )
    return label, params, operands


def _substitute(expression, bindings):
    """Exact symbolic substitution of formal parameters. No arithmetic.

    Identifier tokens matching a formal parameter are replaced by the
    caller's ARGUMENT TEXT verbatim, parenthesised when it is not already a
    single atom so that the substitution cannot change how the surrounding
    text groups. Nothing is evaluated, folded, approximated or converted to
    a machine number: this function only ever rewrites text, which is
    exactly what §8.2.1 freezes.
    """
    if not bindings:
        return expression

    def replace(match):
        name = match.group(0)
        if name not in bindings:
            return name
        value = bindings[name]
        return value if _ATOM_RE.match(value) else f"({value})"

    return _IDENT_TOKEN_RE.sub(replace, expression)


def _refuse_gate(label):
    if label in _FRAME_CLASS:
        raise _sve(
            "M9-QASM-UNSUPPORTED-GATE",
            f"gate {label!r} is a frame/diagonal-class operation. The frozen "
            "production preprocessing manifest (B-1P, Option 1 - "
            "Clifford-core / no frame) admits no frame-class operation "
            "anywhere in the pipeline: such an input must not be silently "
            "dropped, silently materialised, or propagated through an "
            "invented pulse family, and therefore fails closed here",
        )
    if label in _ROTATION_CLASS:
        raise _sve(
            "M9-QASM-PARAMETERISED",
            f"gate {label!r} is a parameterised rotation. Every member of "
            "the frozen logical vocabulary declares zero parameters, and no "
            "parameterised 1Q pulse is admissible (B-1P clause D)",
        )
    raise _sve(
        "M9-QASM-UNSUPPORTED-GATE",
        f"gate {label!r} is outside the frozen supported external surface "
        f"{tuple(sorted(_SUPPORTED_ARITY))}. Elaboration changes what the "
        "pipeline can SEE, never what it can ACCEPT: B-4 authorises no "
        "further decomposition rule, and admitting a primitive is an "
        "append-only act at the B-1P gate, never an adapter convenience",
    )


def _parse_gate_declaration(statement):
    """One ``gate`` declaration. Structural failures are MALFORMED refusals.

    Row `S` of §14.1 requires a structurally malformed declaration to be
    refused AS a malformed-definition refusal, never absorbed into an
    unrelated unsupported-primitive class that would misreport why the
    circuit was rejected, so every structural failure below carries
    ``M9-QASM-GATE-MALFORMED`` and every binding failure carries
    ``M9-QASM-GATE-BINDING``.
    """
    match = _GATE_DECL_RE.match(statement)
    if match is None:
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            "a 'gate' declaration must name an identifier: "
            f"{statement[:60]!r}",
        )
    name, rest = match.group(1), match.group(2)
    if name in _RESERVED_GATE_NAMES:
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"a user-defined gate may not be named {name!r}: the name is a "
            "keyword of the accepted grammar",
        )
    if "{" not in rest or not rest.rstrip().endswith("}"):
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"gate {name!r} has no brace-delimited body",
        )
    opened = rest.index("{")
    signature = rest[:opened].strip()
    body_text = rest.rstrip()[opened + 1:-1]
    if "{" in body_text or "}" in body_text:
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"gate {name!r} contains a nested block; the accepted grammar "
            "admits a flat sequence of gate calls only",
        )

    params = ()
    if signature.startswith("("):
        close = _match_paren(signature, 0)
        if close < 0:
            raise _sve(
                "M9-QASM-GATE-MALFORMED",
                f"gate {name!r} has an unbalanced parameter list",
            )
        params = _split_top(signature[1:close])
        signature = signature[close + 1:].strip()
    qubits = _split_top(signature)

    for group, kind in ((params, "parameter"), (qubits, "qubit")):
        for formal in group:
            if not _IDENT_RE.match(formal):
                raise _sve(
                    "M9-QASM-GATE-MALFORMED",
                    f"gate {name!r} declares a formal {kind} {formal!r} that "
                    "is not a plain identifier",
                )
    if not qubits:
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"gate {name!r} declares no formal qubit operands",
        )
    formals = params + qubits
    if len(set(formals)) != len(formals):
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"gate {name!r} repeats a formal name in {formals}; a repeated "
            "formal has no unique binding",
        )

    parts = body_text.split(";")
    if parts[-1].strip():
        raise _sve(
            "M9-QASM-GATE-MALFORMED",
            f"gate {name!r} has a body statement that is not terminated by "
            f"';': {parts[-1].strip()[:40]!r}",
        )
    body = []
    for raw in parts[:-1]:
        text = raw.strip()
        if not text:
            continue
        try:
            label, call_params, operands = _parse_call(
                text, f"gate {name!r} body"
            )
        except StructuralValidationError as exc:
            raise _sve(
                "M9-QASM-GATE-MALFORMED",
                f"gate {name!r} has a malformed body statement "
                f"{text[:40]!r}: {exc.detail}",
            ) from None
        resolved = []
        for operand in operands:
            if operand[0] != "name" or operand[1] not in qubits:
                raise _sve(
                    "M9-QASM-GATE-BINDING",
                    f"gate {name!r}: body operand in {text[:40]!r} does not "
                    f"resolve to one of the declared formal qubits {qubits}; "
                    "operand resolution must be uniquely determined",
                )
            resolved.append(operand[1])
        body.append((label, call_params, tuple(resolved)))
    return _GateDecl(name=name, params=params, qubits=qubits, body=tuple(body))


def _check_declarations(decls):
    """Cycle detection first, then declaration-order scope. Fails closed.

    The order matters. Cycles are detected over the WHOLE declaration map
    before the scope rule runs, so a self-referential or mutually
    recursive definition is refused as a CYCLE — the reason it is actually
    inadmissible — rather than being absorbed into the forward-reference
    branch, which would misreport why elaboration refused it.
    """
    order = list(decls)
    position = {name: index for index, name in enumerate(order)}
    state = {}

    def visit(name, path):
        mark = state.get(name, 0)
        if mark == 1:
            raise _sve(
                "M9-QASM-GATE-CYCLE",
                "recursive or cyclic gate definition: "
                f"{' -> '.join(path)}. Elaboration must terminate exactly, "
                "so a cyclic definition is refused rather than unrolled to "
                "a depth chosen by the implementation",
            )
        if mark == 2:
            return
        state[name] = 1
        for label, _, _ in decls[name].body:
            if label in decls:
                visit(label, path + [label])
        state[name] = 2

    for name in order:
        visit(name, [name])

    for name, decl in decls.items():
        for label, _, _ in decl.body:
            if label in decls and position[label] >= position[name]:
                raise _sve(
                    "M9-QASM-GATE-MALFORMED",
                    f"gate {name!r} calls {label!r}, which is not declared "
                    "before it; a forward reference has no determined scope "
                    "under the accepted grammar",
                )


def _expand(label, params, operands, decls, path):
    """Recursive syntactic elaboration of one call. Order-preserving.

    Termination is guaranteed by ``_check_declarations``, which has
    already refused every cyclic definition, so recursion depth is bounded
    by the number of declarations.
    """
    decl = decls.get(label)
    if decl is None:
        return ((label, params, operands),)
    if len(operands) != len(decl.qubits):
        raise _sve(
            "M9-QASM-GATE-BINDING",
            f"gate {label!r} declares {len(decl.qubits)} formal qubit(s) but "
            f"is invoked with {len(operands)}; the binding of formals to "
            "actuals is not uniquely determined",
        )
    if len(params) != len(decl.params):
        raise _sve(
            "M9-QASM-GATE-BINDING",
            f"gate {label!r} declares {len(decl.params)} formal parameter(s) "
            f"but is invoked with {len(params)}; the binding of formals to "
            "actuals is not uniquely determined",
        )
    qubit_binding = dict(zip(decl.qubits, operands))
    param_binding = dict(zip(decl.params, params))
    out = []
    for body_label, body_params, body_operands in decl.body:
        bound_operands = tuple(qubit_binding[name] for name in body_operands)
        bound_params = tuple(
            _substitute(expression, param_binding)
            for expression in body_params
        )
        out.extend(
            _expand(body_label, bound_params, bound_operands, decls,
                    path + [label])
        )
    return tuple(out)


def _parse_measurement(statement):
    """Validate one terminal-readout measurement statement."""
    if "->" in statement:
        raise _sve(
            "M9-QASM-MEASUREMENT",
            "the OpenQASM 2 arrow form 'measure q -> c;' is not authorised: "
            "the amendment admits exactly the OpenQASM 3 assignment form "
            "'c[i] = measure q[j];', and OpenQASM 2.0 is never silently "
            "upgraded",
        )
    match = _MEASURE_ASSIGN_RE.match(statement)
    if match is None:
        raise _sve(
            "M9-QASM-MEASUREMENT",
            f"measurement statement {statement[:60]!r} is not the authorised "
            "terminal-readout form 'c[i] = measure q[j];'. No other "
            "measurement semantics is authorised, and a measurement whose "
            "result has no readout sink is refused rather than discarded",
        )
    return match.group(1).strip(), match.group(2).strip()


def _validate_reference(token, declared, kind, rule_id):
    """A ``name`` or ``name[i]`` reference into a declared register."""
    reference = _parse_operand_token(token, kind)
    name = reference[1]
    if name not in declared:
        raise _sve(
            rule_id,
            f"{kind} reference {token!r} names {name!r}, which is not a "
            f"declared {kind} register",
        )
    if reference[0] == "indexed" and reference[2] >= declared[name]:
        raise _sve(
            "M9-QASM-INDEX",
            f"{kind} reference {token!r} lies outside the declared width "
            f"0..{declared[name] - 1}",
        )
    return reference


def parse_qasm3(text):
    """Purely parse the accepted OpenQASM 3 grammar, failing closed.
    
    Accept one header, optional stdgates.inc, static qubit/readout-only bit declarations,
    gate declarations/calls, and permitted terminal barriers/readout. Return only
    the retained quantum body with declaration-order flat operands. No file access,
    third-party parser, or numeric evaluation occurs.
    """
    if type(text) is not str:
        raise _sve(
            "M9-QASM-SYNTAX",
            f"program text must be a plain str, not {type(text).__name__}",
        )
    statements = _statements(text)
    if not statements:
        raise _sve("M9-QASM-HEADER", "empty program: no OPENQASM header found")

    header = _HEADER_RE.match(statements[0])
    if header is None:
        raise _sve(
            "M9-QASM-HEADER",
            "the first statement must be the version header 'OPENQASM "
            f"{QASM_VERSION}', not {statements[0][:60]!r}",
        )
    if header.group(1) != QASM_VERSION:
        raise _sve(
            "M9-QASM-VERSION",
            f"OpenQASM version {header.group(1)!r} is not accepted; the "
            f"frozen subset is exactly version {QASM_VERSION}. OpenQASM 2.0 "
            "is a different language version and is never silently upgraded",
        )

    #
    # Declarations are collected, and every remaining statement is placed
    # into ONE ordered stream tagged by kind. The stream preserves written
    # order exactly, which is what every later stage depends on.
    #
    # Classical `bit` declarations are recorded but never enter the stream:
    # §8.3.1 records that condition 2 constrains where STATEMENTS may
    # occur, not where DECLARATIONS must be written, and the published
    # corpus writes `bit[n] meas;` before the qubit declarations. What must
    # be confined to the terminal suffix is barrier and measurement
    # statements; a declaration must merely be readout-sink-only, which is
    # enforced by admitting no classical construct other than a `bit`
    # declaration and a measurement assignment into it.
    registers = []          # (name, width), in source declaration order
    qubit_widths = {}
    bit_widths = {}
    decls = {}
    stream = []             # ("call", label, params, operands)
    seen_include = False    #   | ("barrier",) | ("measure",)

    for statement in statements[1:]:
        include = _INCLUDE_RE.match(statement)
        if include is not None:
            if include.group(1) != QASM_STDGATES_INCLUDE:
                raise _sve(
                    "M9-QASM-INCLUDE",
                    f"include {include.group(1)!r} is not accepted; the only "
                    f"accepted include is {QASM_STDGATES_INCLUDE!r}, matched "
                    "as a literal and never resolved from disk",
                )
            if seen_include:
                raise _sve("M9-QASM-INCLUDE", "duplicate include directive")
            seen_include = True
            continue

        token = _first_token(statement)

        if token == "gate":
            declaration = _parse_gate_declaration(statement)
            if declaration.name in decls:
                raise _sve(
                    "M9-QASM-GATE-MALFORMED",
                    f"gate {declaration.name!r} is declared more than once; "
                    "a duplicate declaration has no unique body",
                )
            if (declaration.name in _SUPPORTED_ARITY
                    or declaration.name in QASM_CX_ALIASES):
                raise _sve(
                    "M9-QASM-GATE-BINDING",
                    f"gate {declaration.name!r} redeclares a member of the "
                    "frozen supported primitive surface; a later call to it "
                    "would not be uniquely resolvable to either the "
                    "primitive or the declaration",
                )
            decls[declaration.name] = declaration
            continue

        if token == "def":
            raise _sve(
                "M9-QASM-SUBROUTINE",
                "'def' subroutines are not accepted. The elaboration "
                "authority of M8o-D013/M8o-D014 covers OpenQASM 'gate' "
                "declarations ONLY (M8o-D014 (D)): a circuit whose quantum "
                "body requires a 'def' subroutine is UNSUPPORTED, and 'def' "
                "is never silently treated as equivalent to 'gate'",
            )

        if token == "reset":
            raise _sve(
                "M9-QASM-RESET",
                "'reset' is not accepted: it is a non-unitary quantum state "
                "transformation, and the terminal-readout projection admits "
                "a purely unitary retained body (§8.3 condition 5)",
            )

        if token in ("qubit", "qreg"):
            declaration = _QUBIT_DECL_RE.match(statement)
            if declaration is None:
                raise _sve(
                    "M9-QASM-DECLARATION",
                    "quantum registers must be declared with an explicit "
                    f"width as 'qubit[n] name'; {statement[:40]!r} is not "
                    "accepted",
                )
            name, width = declaration.group(2), int(declaration.group(1))
            if name in qubit_widths or name in bit_widths:
                raise _sve(
                    "M9-QASM-DECLARATION",
                    f"register {name!r} is declared more than once; a "
                    "duplicate declaration makes every operand naming it "
                    "ambiguous, so the canonical flattening would have no "
                    "unique target",
                )
            registers.append((name, width))
            qubit_widths[name] = width
            continue

        if token == "bit":
            sized = _BIT_DECL_RE.match(statement)
            single = _BIT_SINGLE_RE.match(statement)
            if sized is None and single is None:
                raise _sve(
                    "M9-QASM-CLASSICAL",
                    f"classical declaration {statement[:40]!r} is not the "
                    "accepted readout-sink form 'bit[n] name' or 'bit name'",
                )
            name = sized.group(2) if sized is not None else single.group(1)
            width = int(sized.group(1)) if sized is not None else 1
            if name in bit_widths or name in qubit_widths:
                raise _sve(
                    "M9-QASM-DECLARATION",
                    f"register {name!r} is declared more than once",
                )
            bit_widths[name] = width
            continue

        if _MEASURE_TOKEN_RE.search(statement) is not None:
            target, source = _parse_measurement(statement)
            _validate_reference(source, qubit_widths, "qubit",
                                "M9-QASM-REGISTER")
            _validate_reference(target, bit_widths, "bit", "M9-QASM-CLASSICAL")
            stream.append(("measure",))
            continue

        if token == "barrier":
            for operand in _split_top(statement[len("barrier"):].strip()):
                _validate_reference(operand, qubit_widths, "qubit",
                                    "M9-QASM-REGISTER")
            stream.append(("barrier",))
            continue

        if token in _CLASSICAL_TOKENS:
            raise _sve(
                "M9-QASM-CLASSICAL",
                f"unsupported construct {token!r}: classical declarations, "
                "control flow and timing constructs are outside the frozen "
                "subset. Refusing them is what keeps §8.3 conditions 3 and 4 "
                "true by construction — no classical value may condition or "
                "otherwise affect quantum execution",
            )

        if _QUBIT_SINGLE_RE.match(statement) is not None:
            raise _sve(
                "M9-QASM-DECLARATION",
                "quantum registers must be declared with an explicit width "
                f"as 'qubit[n] name'; {statement[:40]!r} is not accepted",
            )

        label, params, operands = _parse_call(statement, "program")
        if not qubit_widths:
            raise _sve(
                "M9-QASM-DECLARATION",
                f"gate {label!r} appears before any qubit declaration",
            )
        stream.append(("call", label, params, operands))

    if not registers:
        raise _sve("M9-QASM-DECLARATION", "no quantum register is declared")

    _check_declarations(decls)
    elaborated = []
    for item in stream:
        if item[0] != "call":
            elaborated.append(item)
            continue
        for label, params, operands in _expand(
            item[1], item[2], item[3], decls, []
        ):
            elaborated.append(("call", label, params, operands))

    #
    # Registers in EXACT SOURCE DECLARATION ORDER, local indices ascending
    # within each, consecutive canonical flat indices 0,1,2,... The mapping
    # is reproducible from the source text alone: no architecture, routing,
    # gate-usage or result information enters it.
    flat = {}
    qubit_map = []
    for name, width in registers:
        for local in range(width):
            index = len(flat)
            flat[(name, local)] = index
            qubit_map.append(((name, local), index))
    n_qubits = len(flat)

    def flat_index(reference, label):
        if reference[0] == "name":
            raise _sve(
                "M9-QASM-OPERANDS",
                f"{label}: operand {reference[1]!r} addresses a whole "
                "register; every admitted quantum operand must be an "
                "explicit indexed qubit so that its canonical logical "
                "identity is unique",
            )
        _, name, local = reference
        if name not in qubit_widths:
            raise _sve(
                "M9-QASM-REGISTER",
                f"{label}: operand names register {name!r}, which is not a "
                "declared quantum register",
            )
        if local >= qubit_widths[name]:
            raise _sve(
                "M9-QASM-INDEX",
                f"{label}: operand {name}[{local}] lies outside the declared "
                f"width 0..{qubit_widths[name] - 1}",
            )
        return flat[(name, local)]

    flattened = []
    for item in elaborated:
        if item[0] != "call":
            flattened.append(item)
            continue
        _, label, params, operands = item
        flattened.append((
            "call", label, params,
            tuple(flat_index(reference, label) for reference in operands),
        ))

    #
    # The retained body is the prefix up to and including the LAST quantum
    # operation. Everything after it is barriers and terminal readout only,
    # and is projected away; a measurement or a barrier occurring before it
    # fails closed with the reason that names which condition it violated.
    last_quantum = -1
    for position, item in enumerate(flattened):
        if item[0] == "call":
            last_quantum = position
    for position, item in enumerate(flattened):
        if position >= last_quantum:
            continue
        if item[0] == "measure":
            raise _sve(
                "M9-QASM-MEASUREMENT",
                f"measurement at statement {position} is followed by a "
                f"retained quantum operation at statement {last_quantum}. "
                "The authorised projection admits a PURE TERMINAL READOUT "
                "SUFFIX only: no mid-circuit measurement, and no quantum "
                "operation after the first terminal measurement (§8.3 "
                "conditions 1 and 2). Measurement is never silently deleted",
            )
        if item[0] == "barrier":
            raise _sve(
                "M9-QASM-BARRIER",
                f"barrier at statement {position} occurs before a retained "
                f"quantum operation at statement {last_quantum}. The barrier "
                "rule is a STRICT SUFFIX RULE and is never generalised to "
                "'all barriers may be dropped' (§8.3.1): 'barrier' is not a "
                "member of M3_LOGICAL_OPS (M3-D016), so a barrier that is "
                "not part of the terminal readout suffix is UNSUPPORTED",
            )

    ops = []
    for item in flattened[:last_quantum + 1]:
        if item[0] != "call":
            continue
        _, label, params, operands = item
        if params:
            raise _sve(
                "M9-QASM-PARAMETERISED",
                f"gate {label!r} carries parameters {params} after complete "
                "elaboration; every member of the frozen logical vocabulary "
                "declares zero parameters, so a parameter surviving at "
                "primitive level is UNSUPPORTED (M8o-D014 (E)). Parameters "
                "are bound symbolically and are never evaluated",
            )
        canonical = "cx" if label in QASM_CX_ALIASES else label
        if canonical not in _SUPPORTED_ARITY:
            _refuse_gate(label)
        arity = _SUPPORTED_ARITY[canonical]
        if len(operands) != arity:
            raise _sve(
                "M9-QASM-OPERANDS",
                f"gate {label!r} takes exactly {arity} operand(s), got "
                f"{len(operands)}",
            )
        if len(set(operands)) != len(operands):
            raise _sve(
                "M9-QASM-OPERANDS",
                f"gate {label!r} repeats an operand {operands}; a two-qubit "
                "operation requires distinct qubits",
            )
        ops.append(QasmOp(canonical, operands))

    if ORIGINAL_SWAP_LABEL in text:
        raise _sve(
            "M9-QASM-RESERVED-LABEL",
            f"the reserved provenance marker {ORIGINAL_SWAP_LABEL!r} appears "
            "in the external program text; it is reserved for SWAP "
            "provenance bookkeeping and must not be forgeable by input",
        )
    return QasmProgram(
        n_qubits=n_qubits,
        registers=tuple(registers),
        qubit_map=tuple(qubit_map),
        ops=tuple(ops),
    )


def normalise_to_logical(program):
    """Convert QasmProgram to the closed logical surface without cancellation.
    
    cx(c,t) alone rewrites to h(t), cz(c,t), h(t); cz/h/swap map to themselves.
    Emission order and adjacent CZ pairs are preserved. Parsing has already completed
    elaboration, flattening, and terminal projection; cx never enters M3_LOGICAL_OPS.
    """
    if type(program) is not QasmProgram:
        raise _sve(
            "M9-QASM-SYNTAX",
            f"input must be exactly QasmProgram, not {type(program).__name__}",
            type_name="LogicalCircuitData",
        )
    if program.n_qubits <= 0:
        raise _sve(
            "M9-NORM-EMPTY-DOMAIN",
            "the declared logical domain is empty; a circuit with no qubits "
            "has no admissible placement",
            type_name="LogicalCircuitData",
        )
    ops = []
    for op in program.ops:
        if op.label == "cx":
            control, target = op.operands
            ops.append(LogicalOpData("h", (target,)))
            ops.append(LogicalOpData("cz", (control, target)))
            ops.append(LogicalOpData("h", (target,)))
        else:
            ops.append(LogicalOpData(op.label, op.operands))
    return LogicalCircuitData(n_logical_qubits=program.n_qubits, ops=tuple(ops))
