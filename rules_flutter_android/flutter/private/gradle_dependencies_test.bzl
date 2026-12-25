"""Behavior tests for static Gradle dependency reading."""

load("@bazel_skylib//lib:unittest.bzl", "asserts", "unittest")
load(":gradle_dependencies.bzl", "read_dependencies")

visibility(["//flutter/private"])

def _read(text):
    all_mode, debug_only, release_only, unread = read_dependencies(text)
    return all_mode, debug_only, release_only, unread

def _reads_supported_forms_impl(ctx):
    env = unittest.begin(ctx)
    asserts.equals(env, (["g:a:1", "g:b:2", "g:c:3", "g:d:4", "g:e:5"], [], [], []), _read("""
def version = "1"
val other = '2'
dependencies {
  implementation "g:a:$version"
  api("g:b:$other")
  add("runtimeOnly", "g:c:3")
  "compileOnly"("g:d:4")
  project.dependencies { deps -> deps.compileOnlyApi("g:e:5") }
}
"""))
    asserts.equals(env, (["g:a:1"], [], [], []), _read("""
dependencies {
  implementation(
    "g:a:1",
  )
}
"""))
    asserts.equals(env, (["g:a:1"], [], [], []), _read("""
buildscript { dependencies { classpath("g:build:9") } }
dependencies { implementation("g:a:1") }
"""))
    return unittest.end(env)

_reads_supported_forms_test = unittest.make(_reads_supported_forms_impl)

def _gates_unread_forms_impl(ctx):
    env = unittest.begin(ctx)
    for declaration in [
        "implementation(libs.androidx.core)",
        "api(platform(\"g:bom:1\"))",
        "runtimeOnly(\"g:a:1\" + suffix)",
        "compileOnly \"g:$group:1\"",
        "add(\"runtimeOnly\", libs.core)",
        "deps.compileOnlyApi(libs.api)",
        "debugImplementation(libs.debug)",
        "releaseRuntimeOnly(platform(\"g:bom:1\"))",
    ]:
        result = _read("dependencies { " + declaration + " }")
        asserts.equals(env, ([], [], [], [declaration]), result, declaration)
    asserts.equals(env, ([], [], [], []), _read("dependencies { testImplementation(libs.test) }"))
    asserts.equals(env, ([], [], [], []), _read("dependencies { compileOnly files(\"api.jar\") }"))
    return unittest.end(env)

_gates_unread_forms_test = unittest.make(_gates_unread_forms_impl)

def _reads_only_live_declarations_impl(ctx):
    env = unittest.begin(ctx)
    for name, body in {
        "line comment": """// implementation("g:no:1")
  implementation("g:a:1") // api(libs.no)""",
        "block comment": """/* implementation("g:no:1")
  api(libs.no) */ implementation("g:a:1")""",
        "text in a raw string": """def note = '''
  implementation("g:no:1")
'''
  implementation("g:a:1")""",
        "raw string coordinate": "implementation('''g:a:1''')",
        "backticks": "`implementation`(\"g:a:1\")",
        "braced variable": """def v = "1"
  implementation "g:a:${v}\"""",
        "closure parameter": "with { deps -> implementation(\"g:a:1\") }",
        "condition": "if (project.hasProperty(\"x\")) implementation(\"g:a:1\")",
        "configuration lookup": """configurations.getByName("implementation").exclude(group = "g")
  implementation("g:a:1")""",
        "stdlib coordinate": """implementation "org.jetbrains.kotlin:kotlin-stdlib-jdk8:$kotlin_version"
  implementation("g:a:1")""",
        "stdlib shorthand": """implementation(kotlin("stdlib"))
  implementation("g:a:1")""",
    }.items():
        asserts.equals(env, (["g:a:1"], [], [], []), _read("dependencies {\n  " + body + "\n}"), name)
    return unittest.end(env)

_reads_only_live_declarations_test = unittest.make(_reads_only_live_declarations_impl)

def _reports_what_it_cannot_read_impl(ctx):
    env = unittest.begin(ctx)
    for name, (body, unread) in {
        "computed configuration": (
            "add(\"implementation\" + suffix, \"g:a:1\")",
            "add(\"implementation\" + suffix, \"g:a:1\")",
        ),
        "configuration passed by name": (
            "add(configurations.implementation.name, libs.x)",
            "add(configurations.implementation.name, libs.x)",
        ),
        "add on a receiver": (
            "deps.add(\"implementation\", libs.x)",
            "deps.add(\"implementation\", libs.x)",
        ),
        "configuration name as data": (
            "[\"runtimeOnly\"].each { add(it, \"g:a:1\") }",
            "[\"runtimeOnly\"].each",
        ),
        "nested call": (
            "register(implementation(\"g:a:1\"))",
            "register(implementation(\"g:a:1\"))",
        ),
        "local jar on the runtime classpath": (
            "implementation files(\"api.jar\")",
            "implementation files(\"api.jar\")",
        ),
        "variable with two values": (
            "def v = \"1\"\n  v = \"2\"\n  implementation \"g:a:$v\"",
            "implementation \"g:a:$v\"",
        ),
    }.items():
        asserts.equals(env, ([], [], [], [unread]), _read("dependencies {\n  " + body + "\n}"), name)

    result = _read("def p = ~/[\"']/\ndependencies {\n  implementation(\"g:a:1\")\n}")
    asserts.equals(env, ([], [], []), result[:3], "unbalanced file")
    asserts.true(env, len(result[3]) > 0, "unbalanced file")
    return unittest.end(env)

_reports_what_it_cannot_read_test = unittest.make(_reports_what_it_cannot_read_impl)

def _drops_constraints_only_impl(ctx):
    env = unittest.begin(ctx)
    asserts.equals(env, (["g:kept:1"], [], [], []), _read("""
dependencies {
  constraints { implementation(libs.ignored) }
  implementation("g:kept:1")
  constraints {
    implementation("g:nested:2")
    constraints { runtimeOnly(libs.nested) }
  }
}
"""))
    asserts.equals(env, (["g:kept:1"], [], [], []), _read("""
def note = "constraints { runtimeOnly(libs.noise) }"
dependencies { implementation("g:kept:1") }
"""))
    asserts.equals(env, (["g:kept:1"], [], [], []), _read("""
dependencies {
  constraints.implementation("g:ignored:1")
  constraints.runtimeOnly(libs.ignored)
  constraints.add("api", "g:ignored:2")
  project.dependencies.constraints.add("runtimeOnly", libs.also_ignored)
  if (project.hasProperty("x")) constraints.implementation("g:ignored:3")
  it.constraints.runtimeOnly(libs.ignored)
  implementation("g:kept:1")
}
"""))
    asserts.equals(env, ([], [], [], []), _read("""
project.dependencies.with { deps -> deps.constraints.implementation("g:ignored:1") }
"""))
    asserts.equals(env, 1, len(_read("""
dependencies { implementation(constraints.version) }
""")[3]))
    return unittest.end(env)

_drops_constraints_only_test = unittest.make(_drops_constraints_only_impl)

def _reads_mode_specific_configurations_impl(ctx):
    env = unittest.begin(ctx)
    all_mode, debug_only, release_only, unread = _read("""
dependencies {
  implementation("g:all:1")
  api("g:api:1")
  compileOnly("g:compile:1")
  compileOnlyApi("g:compile-api:1")
  runtimeOnly("g:runtime:1")
  debugImplementation("g:debug-implementation:1")
  debugApi("g:debug-api:1")
  debugCompileOnly("g:debug-compile:1")
  debugCompileOnlyApi("g:debug-compile-api:1")
  debugRuntimeOnly("g:debug-runtime:1")
  releaseImplementation("g:release-implementation:1")
  releaseApi("g:release-api:1")
  releaseCompileOnly("g:release-compile:1")
  releaseCompileOnlyApi("g:release-compile-api:1")
  releaseRuntimeOnly("g:release-runtime:1")
}
""")
    asserts.equals(env, ["g:all:1", "g:api:1", "g:compile:1", "g:compile-api:1", "g:runtime:1"], all_mode)
    asserts.equals(env, ["g:debug-implementation:1", "g:debug-api:1", "g:debug-compile:1", "g:debug-compile-api:1", "g:debug-runtime:1"], debug_only)
    asserts.equals(env, ["g:release-implementation:1", "g:release-api:1", "g:release-compile:1", "g:release-compile-api:1", "g:release-runtime:1"], release_only)
    asserts.equals(env, [], unread)
    return unittest.end(env)

_reads_mode_specific_configurations_test = unittest.make(_reads_mode_specific_configurations_impl)

def _merges_duplicate_artifacts_impl(ctx):
    env = unittest.begin(ctx)
    asserts.equals(env, (["g:a:2", "g:b:1"], [], [], []), _read("""
dependencies {
  implementation("g:a:1")
  implementation("g:b:1")
  implementation("g:a:2")
}
"""))
    return unittest.end(env)

_merges_duplicate_artifacts_test = unittest.make(_merges_duplicate_artifacts_impl)

def gradle_dependencies_test_suite(name):
    unittest.suite(
        name,
        _reads_supported_forms_test,
        _gates_unread_forms_test,
        _reads_only_live_declarations_test,
        _reports_what_it_cannot_read_test,
        _drops_constraints_only_test,
        _reads_mode_specific_configurations_test,
        _merges_duplicate_artifacts_test,
    )
