import com.sun.source.tree.*;
import com.sun.source.util.JavacTask;
import com.sun.source.util.TreePath;
import com.sun.source.util.Trees;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import javax.lang.model.element.*;
import javax.lang.model.type.TypeKind;
import javax.lang.model.util.Elements;
import javax.lang.model.util.Types;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;

/** Turns javac's attributed syntax trees into the subset consumed by the extractor. */
public final class SourceModel {
    private final Path root;
    private final Trees trees;
    private final Types types;
    private final Elements elements;
    private final Map<String, Object> methods = new LinkedHashMap<>();
    private final Map<String, Object> records = new LinkedHashMap<>();
    private final Map<String, Object> enums = new LinkedHashMap<>();
    private final Map<String, Object> beans = new LinkedHashMap<>();
    private final List<ExecutableElement> declarations = new ArrayList<>();

    private SourceModel(Path root, JavacTask task) {
        this.root = root;
        trees = Trees.instance(task);
        types = task.getTypes();
        elements = task.getElements();
    }

    public static void main(String[] args) throws Exception {
        // The synthetic benchmark uses the same source launcher and compiler as extraction.
        if (args.length > 0 && args[0].equals("--measure-launch")) {
            return;
        }
        boolean measureParse = args.length > 0 && args[0].equals("--measure-parse");
        if (measureParse) {
            args = Arrays.copyOfRange(args, 1, args.length);
        }
        var compiler = ToolProvider.getSystemJavaCompiler();
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        try (var files = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            var sources = files.getJavaFileObjectsFromStrings(Arrays.asList(args).subList(3, args.length));
            var options = List.of("--release", "17", "-proc:none", "-classpath", args[1], "-sourcepath", args[2]);
            var task = (JavacTask) compiler.getTask(null, files, diagnostics, options, null, sources);
            var units = new ArrayList<CompilationUnitTree>();
            long parseStart = measureParse ? System.nanoTime() : 0;
            task.parse().forEach(units::add);
            task.analyze();
            if (measureParse) {
                System.err.println(System.nanoTime() - parseStart);
            }
            var model = new SourceModel(Path.of(args[0]), task);
            for (var unit : units) {
                for (var declaration : unit.getTypeDecls()) {
                    model.addClass(new TreePath(new TreePath(unit), declaration));
                }
            }
            var errors = diagnostics.getDiagnostics().stream()
                    .filter(diagnostic -> diagnostic.getKind() == Diagnostic.Kind.ERROR)
                    .map(diagnostic -> object("file", diagnostic.getSource() == null
                                    ? null : model.relativeFile(diagnostic.getSource()),
                            "line", Math.max(1, diagnostic.getLineNumber()), "code", diagnostic.getCode()))
                    .toList();
            var output = new StringBuilder();
            appendJson(output, object("methods", model.methods, "records", model.records,
                    "enums", model.enums, "beans", model.beans, "dispatch", model.dispatch(), "errors", errors));
            System.out.write(output.toString().getBytes(StandardCharsets.UTF_8));
        }
    }

    private String relativeFile(JavaFileObject file) {
        return root.relativize(Path.of(file.toUri())).toString().replace(java.io.File.separatorChar, '/');
    }

    private void addClass(TreePath path) {
        if (!(path.getLeaf() instanceof ClassTree declaration)
                || !(trees.getElement(path) instanceof TypeElement type)) {
            return;
        }
        String owner = type.getQualifiedName().toString();
        if (type.getKind() == ElementKind.ENUM) {
            enums.put(owner, type.getEnclosedElements().stream()
                    .filter(member -> member.getKind() == ElementKind.ENUM_CONSTANT)
                    .map(member -> member.getSimpleName().toString()).toList());
        }
        if (type.getKind() == ElementKind.RECORD) {
            var components = type.getRecordComponents().stream().map(component -> {
                String name = component.getSimpleName().toString();
                return object("name", name, "wire", wireName(component, name),
                        "type", types.erasure(component.asType()).toString());
            }).toList();
            records.put(owner, components);
        }
        if (type.getKind() == ElementKind.CLASS) {
            addBean(path, declaration, owner);
        }
        for (var member : declaration.getMembers()) {
            var memberPath = new TreePath(path, member);
            if (member instanceof ClassTree) {
                addClass(memberPath);
            } else if (member instanceof MethodTree method
                    && trees.getSourcePositions().getEndPosition(path.getCompilationUnit(), member) >= 0
                    && trees.getElement(memberPath) instanceof ExecutableElement element) {
                if (element.getKind() == ElementKind.METHOD) {
                    declarations.add(element);
                }
                if (method.getBody() != null) {
                    methods.put(methodKey(element), object("point", point(memberPath),
                            "parameters", nodes(memberPath, method.getParameters()),
                            "lombok_logger", hasLombokLogger(path, declaration),
                            "body", node(memberPath, method.getBody())));
                }
            }
        }
    }

    private void addBean(TreePath path, ClassTree declaration, String owner) {
        var annotations = annotationNames(path, declaration.getModifiers());
        boolean getter = annotations.contains("lombok.Data") || annotations.contains("lombok.Getter")
                || annotations.contains("lombok.Value");
        boolean setter = annotations.contains("lombok.Data") || annotations.contains("lombok.Setter");
        boolean builder = annotations.contains("lombok.Builder") || annotations.contains("lombok.experimental.SuperBuilder");
        boolean customAccessors = annotations.contains("lombok.experimental.Accessors");
        var fields = new LinkedHashMap<String, Object>();
        for (var member : declaration.getMembers()) {
            var fieldPath = new TreePath(path, member);
            if (!(member instanceof VariableTree variable) || !(trees.getElement(fieldPath) instanceof VariableElement field)
                    || field.getModifiers().contains(Modifier.STATIC)) {
                continue;
            }
            String name = field.getSimpleName().toString();
            var fieldAnnotations = annotationNames(path, variable.getModifiers());
            boolean conventionalAccessors = !customAccessors && !fieldAnnotations.contains("lombok.experimental.Accessors");
            fields.put(name, object("name", name, "wire", fieldWireName(path, variable, name),
                    "type", qualify(path, types.erasure(field.asType()).toString()),
                    "value_type", typeShape(new TreePath(fieldPath, variable.getType())),
                    "getter", conventionalAccessors && (getter || fieldAnnotations.contains("lombok.Getter")),
                    "setter", conventionalAccessors && !field.getModifiers().contains(Modifier.FINAL)
                            && (setter || fieldAnnotations.contains("lombok.Setter"))));
        }
        var parent = declaration.getExtendsClause();
        beans.put(owner, object("fields", fields, "builder", builder && !customAccessors,
                "parent", parent == null ? null : typeShape(new TreePath(path, parent)),
                "type_parameters", declaration.getTypeParameters().stream().map(p -> p.getName().toString()).toList()));
    }

    private Set<String> annotationNames(TreePath path, ModifiersTree modifiers) {
        return modifiers.getAnnotations().stream().map(annotation -> qualify(path, annotation.getAnnotationType().toString()))
                .collect(Collectors.toSet());
    }

    private String fieldWireName(TreePath path, VariableTree variable, String fallback) {
        for (var annotation : variable.getModifiers().getAnnotations()) {
            String type = qualify(path, annotation.getAnnotationType().toString());
            boolean json = type.equals("com.fasterxml.jackson.annotation.JsonProperty")
                    || type.equals("com.google.gson.annotations.SerializedName");
            boolean xml = type.equals("javax.xml.bind.annotation.XmlElement") || type.equals("jakarta.xml.bind.annotation.XmlElement");
            if (!json && !xml) continue;
            for (var argument : annotation.getArguments()) {
                ExpressionTree value = argument;
                if (argument instanceof AssignmentTree assignment) {
                    if (!assignment.getVariable().toString().equals(xml ? "name" : "value")) continue;
                    value = assignment.getExpression();
                }
                if (value instanceof LiteralTree literal && literal.getValue() instanceof String name && !name.isEmpty()) {
                    return name;
                }
            }
        }
        return fallback;
    }

    private boolean hasLombokLogger(TreePath path, ClassTree declaration) {
        return declaration.getModifiers().getAnnotations().stream()
                .map(annotation -> qualify(path, annotation.getAnnotationType().toString()))
                .anyMatch(name -> name.startsWith("lombok.extern.")
                        || name.equals("lombok.CustomLog"));
    }

    private Map<String, List<String>> dispatch() {
        var candidates = new LinkedHashMap<String, List<String>>();
        var byName = declarations.stream().collect(Collectors.groupingBy(Element::getSimpleName));
        for (var base : declarations) {
            var implementations = new ArrayList<String>();
            for (var candidate : byName.get(base.getSimpleName())) {
                var signature = methodKey(candidate);
                if (methods.containsKey(signature) && (candidate == base
                        || elements.overrides(candidate, base, (TypeElement) candidate.getEnclosingElement()))) {
                    implementations.add(signature);
                }
            }
            candidates.put(methodKey(base), implementations.stream().distinct().sorted().toList());
        }
        return candidates;
    }

    private String wireName(RecordComponentElement component, String fallback) {
        // Depending on the annotation target, javac may place it on the accessor or backing field.
        var elements = new ArrayList<Element>();
        elements.add(component);
        elements.add(component.getAccessor());
        for (var member : component.getEnclosingElement().getEnclosedElements()) {
            if (member.getKind() == ElementKind.FIELD && member.getSimpleName().contentEquals(fallback)) {
                elements.add(member);
            }
        }
        for (var element : elements) {
            for (var annotation : element.getAnnotationMirrors()) {
                if (!annotation.getAnnotationType().toString().equals("com.fasterxml.jackson.annotation.JsonProperty")) {
                    continue;
                }
                for (var entry : annotation.getElementValues().entrySet()) {
                    if (entry.getKey().getSimpleName().contentEquals("value")
                            && entry.getValue().getValue() instanceof String wire && !wire.isEmpty()) {
                        return wire;
                    }
                }
            }
        }
        return fallback;
    }

    private String methodKey(ExecutableElement method) {
        String parameters = method.getParameters().stream()
                .map(parameter -> types.erasure(parameter.asType()).toString()).collect(Collectors.joining(","));
        return ((TypeElement) method.getEnclosingElement()).getQualifiedName()
                + "#" + method.getSimpleName() + "(" + parameters + ")";
    }

    private Map<String, Object> point(TreePath path) {
        return point(path, path.getLeaf(), null);
    }

    private Map<String, Object> point(TreePath path, Tree tree, String trailingName) {
        var unit = path.getCompilationUnit();
        long position = Math.max(0, trees.getSourcePositions().getStartPosition(unit, tree));
        if (trailingName != null) {
            position = Math.max(position, trees.getSourcePositions().getEndPosition(unit, tree) - trailingName.length());
        }
        return object("file", relativeFile(unit.getSourceFile()), "line", unit.getLineMap().getLineNumber(position),
                "column", unit.getLineMap().getColumnNumber(position));
    }

    private String qualify(TreePath path, String name) {
        var unit = path.getCompilationUnit();
        for (var declaration : unit.getImports()) {
            String imported = declaration.getQualifiedIdentifier().toString();
            if (!declaration.isStatic() && imported.endsWith("." + name)) {
                return imported;
            }
            if (!declaration.isStatic() && imported.equals("lombok.*")
                    && Set.of("Data", "Getter", "Setter", "Value", "Builder").contains(name)) {
                return "lombok." + name;
            }
        }
        return name;
    }

    private Map<String, Object> typeShape(TreePath path) {
        if (path.getLeaf() instanceof ParameterizedTypeTree generic) {
            var raw = typeShape(new TreePath(path, generic.getType()));
            raw.put("arguments", generic.getTypeArguments().stream().map(arg -> typeShape(new TreePath(path, arg))).toList());
            return raw;
        }
        var type = trees.getTypeMirror(path);
        if (type != null && type.getKind() == TypeKind.TYPEVAR) {
            return object("name", type.toString(), "arguments", List.of(), "variable", true);
        }
        String name = type == null || type.getKind() == TypeKind.ERROR ? path.getLeaf().toString() : types.erasure(type).toString();
        return object("name", qualify(path, name), "arguments", List.of());
    }

    private String variableKey(Element element) {
        if (element instanceof VariableElement) {
            var definition = trees.getPath(element);
            if (definition != null) {
                var location = point(definition);
                return location.get("file") + ":" + location.get("line") + ":" + location.get("column");
            }
        }
        return null;
    }

    private List<Object> nodes(TreePath parent, List<? extends Tree> children) {
        return children.stream().map(child -> node(parent, child)).toList();
    }

    private Object node(TreePath parent, Tree tree) {
        if (tree == null) {
            return null;
        }
        var path = new TreePath(parent, tree);
        var element = trees.getElement(path);
        var data = object("kind", tree.getKind().name(), "point", point(path));
        if (tree instanceof ExpressionTree || tree instanceof VariableTree) {
            var type = trees.getTypeMirror(path);
            if (type != null && type.getKind() != TypeKind.ERROR) {
                data.put("type", types.erasure(type).toString());
            } else if (type != null) {
                data.put("type_hint", qualify(path, types.erasure(type).toString()));
            }
        }

        if (tree instanceof BlockTree block) {
            data.put("statements", nodes(path, block.getStatements()));
        } else if (tree instanceof VariableTree variable) {
            data.put("name", variable.getName().toString());
            data.put("key", variableKey(element));
            data.put("value", node(path, variable.getInitializer()));
        } else if (tree instanceof ReturnTree statement) {
            data.put("value", node(path, statement.getExpression()));
        } else if (tree instanceof ThrowTree statement) {
            data.put("value", node(path, statement.getExpression()));
        } else if (tree instanceof TryTree statement) {
            data.put("resources", nodes(path, statement.getResources()));
            data.put("body", node(path, statement.getBlock()));
            data.put("catches", nodes(path, statement.getCatches()));
            data.put("finally", node(path, statement.getFinallyBlock()));
        } else if (tree instanceof CatchTree clause) {
            data.put("parameter", node(path, clause.getParameter()));
            data.put("body", node(path, clause.getBlock()));
        } else if (tree instanceof EnhancedForLoopTree loop) {
            data.put("parameter", node(path, loop.getVariable()));
            data.put("iterable", node(path, loop.getExpression()));
            data.put("body", node(path, loop.getStatement()));
        } else if (tree instanceof ExpressionStatementTree statement) {
            data.put("value", node(path, statement.getExpression()));
        } else if (tree instanceof IfTree statement) {
            data.put("test", node(path, statement.getCondition()));
            data.put("yes", node(path, statement.getThenStatement()));
            data.put("no", node(path, statement.getElseStatement()));
        } else if (tree instanceof ConditionalExpressionTree expression) {
            data.put("test", node(path, expression.getCondition()));
            data.put("yes", node(path, expression.getTrueExpression()));
            data.put("no", node(path, expression.getFalseExpression()));
        } else if (tree instanceof LambdaExpressionTree lambda) {
            data.put("parameters", nodes(path, lambda.getParameters()));
            data.put("body", node(path, lambda.getBody()));
        } else if (tree instanceof ParenthesizedTree expression) {
            data.put("value", node(path, expression.getExpression()));
        } else if (tree instanceof TypeCastTree expression) {
            data.put("value", node(path, expression.getExpression()));
        } else if (tree instanceof BinaryTree expression) {
            data.put("left", node(path, expression.getLeftOperand()));
            data.put("right", node(path, expression.getRightOperand()));
        } else if (tree instanceof UnaryTree expression) {
            data.put("value", node(path, expression.getExpression()));
        } else if (tree instanceof AssignmentTree expression) {
            data.put("key", variableKey(trees.getElement(new TreePath(path, expression.getVariable()))));
            data.put("local", expression.getVariable() instanceof IdentifierTree && isLocal(path, expression.getVariable()));
            data.put("target", node(path, expression.getVariable()));
            data.put("value", node(path, expression.getExpression()));
        } else if (tree instanceof CompoundAssignmentTree expression) {
            data.put("key", variableKey(trees.getElement(new TreePath(path, expression.getVariable()))));
            data.put("local", expression.getVariable() instanceof IdentifierTree && isLocal(path, expression.getVariable()));
            data.put("value", node(path, expression.getExpression()));
        } else if (tree instanceof LiteralTree literal) {
            data.put("literal", literal.getValue());
        } else if (tree instanceof IdentifierTree || tree instanceof MemberSelectTree) {
            data.put("key", variableKey(element));
            data.put("name", tree instanceof IdentifierTree identifier ? identifier.getName().toString()
                    : ((MemberSelectTree) tree).getIdentifier().toString());
            if (element instanceof TypeElement type) {
                data.put("type_name", qualify(path, type.getQualifiedName().toString()));
            }
            if (tree instanceof MemberSelectTree member && member.getIdentifier().contentEquals("class")) {
                var expression = new TreePath(path, member.getExpression());
                var type = trees.getTypeMirror(expression);
                if (type != null) {
                    data.put("class_literal", qualify(path, types.erasure(type).toString()));
                }
            }
            if (element instanceof VariableElement variable && variable.getConstantValue() != null) {
                data.put("literal", variable.getConstantValue());
            }
            if (element instanceof VariableElement variable && !data.containsKey("type")) {
                var definition = trees.getPath(variable);
                if (definition != null && definition.getLeaf() instanceof VariableTree declared && declared.getType() != null) {
                    data.put("declared_type", typeShape(new TreePath(definition, declared.getType())).get("name"));
                }
            }
            if (element instanceof VariableElement variable && variable.getKind() == ElementKind.FIELD
                    && variable.getEnclosingElement() instanceof TypeElement owner && !variable.getModifiers().contains(Modifier.STATIC)) {
                data.put("field_owner", owner.getQualifiedName().toString());
                if (tree instanceof MemberSelectTree member) {
                    data.put("receiver", node(path, member.getExpression()));
                }
            }
        } else if (tree instanceof MethodInvocationTree invocation) {
            var selection = invocation.getMethodSelect();
            if (selection instanceof MemberSelectTree member) {
                data.put("method", member.getIdentifier().toString());
                data.put("point", point(path, selection, member.getIdentifier().toString()));
                data.put("receiver", node(new TreePath(path, member), member.getExpression()));
            } else if (selection instanceof IdentifierTree identifier) {
                data.put("method", identifier.getName().toString());
            }
            data.put("args", nodes(path, invocation.getArguments()));
            addExecutable(data, element);
        } else if (tree instanceof NewClassTree construction) {
            data.put("args", nodes(path, construction.getArguments()));
            data.put("anonymous", construction.getClassBody() != null);
            if (construction.getClassBody() != null) {
                boolean customBody = construction.getClassBody().getMembers().stream()
                        .anyMatch(member -> trees.getSourcePositions().getEndPosition(path.getCompilationUnit(), member) >= 0);
                data.put("custom_body", customBody);
            }
            Tree identifier = construction.getIdentifier();
            data.put("construction_type", typeShape(new TreePath(path, identifier)));
            if (identifier instanceof ParameterizedTypeTree generic) identifier = generic.getType();
            data.put("owner_hint", qualify(path, identifier.toString()));
            addExecutable(data, element);
        }
        return data;
    }

    private boolean isLocal(TreePath path, Tree variable) {
        var element = trees.getElement(new TreePath(path, variable));
        return element != null && Set.of(ElementKind.LOCAL_VARIABLE, ElementKind.PARAMETER).contains(element.getKind());
    }

    private void addExecutable(Map<String, Object> data, Element element) {
        if (!(element instanceof ExecutableElement executable)
                || !(executable.getEnclosingElement() instanceof TypeElement owner)
                || owner.asType().getKind() == TypeKind.ERROR) {
            return;
        }
        data.put("owner", owner.getQualifiedName().toString());
        data.put("method", executable.getSimpleName().toString());
        data.put("signature", methodKey(executable));
        data.put("abstract", executable.getModifiers().contains(Modifier.ABSTRACT));
        data.put("fixed", executable.getModifiers().stream()
                .anyMatch(Set.of(Modifier.PRIVATE, Modifier.STATIC, Modifier.FINAL)::contains)
                || owner.getModifiers().contains(Modifier.FINAL));
    }

    private static Map<String, Object> object(Object... pairs) {
        var result = new LinkedHashMap<String, Object>();
        for (int i = 0; i < pairs.length; i += 2) {
            result.put((String) pairs[i], pairs[i + 1]);
        }
        return result;
    }

    private static void appendJson(StringBuilder output, Object value) {
        if (value instanceof Map<?, ?> map) {
            output.append('{');
            boolean first = true;
            for (var entry : map.entrySet()) {
                if (!first) output.append(',');
                first = false;
                appendJson(output, entry.getKey());
                output.append(':');
                appendJson(output, entry.getValue());
            }
            output.append('}');
        } else if (value instanceof List<?> list) {
            output.append('[');
            boolean first = true;
            for (var item : list) {
                if (!first) output.append(',');
                first = false;
                appendJson(output, item);
            }
            output.append(']');
        } else if (value instanceof String || value instanceof Character) {
            output.append('"');
            for (char character : value.toString().toCharArray()) {
                if (character == '"' || character == '\\') {
                    output.append('\\').append(character);
                } else if (character < 32 || Character.isSurrogate(character)) {
                    output.append(String.format("\\u%04x", (int) character));
                } else {
                    output.append(character);
                }
            }
            output.append('"');
        } else {
            output.append(value);
        }
    }
}
