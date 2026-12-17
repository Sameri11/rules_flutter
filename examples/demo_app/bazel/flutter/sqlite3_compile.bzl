"""Android SQLite amalgamation actions."""

_DEFINES = [
    "SQLITE_ENABLE_DBSTAT_VTAB",
    "SQLITE_ENABLE_FTS5",
    "SQLITE_ENABLE_RTREE",
    "SQLITE_ENABLE_MATH_FUNCTIONS",
    "SQLITE_DQS=0",
    "SQLITE_DEFAULT_MEMSTATUS=0",
    "SQLITE_TEMP_STORE=2",
    "SQLITE_MAX_EXPR_DEPTH=0",
    "SQLITE_STRICT_SUBTYPE=1",
    "SQLITE_OMIT_AUTHORIZATION",
    "SQLITE_OMIT_DECLTYPE",
    "SQLITE_OMIT_DEPRECATED",
    "SQLITE_OMIT_PROGRESS_CALLBACK",
    "SQLITE_OMIT_SHARED_CACHE",
    "SQLITE_OMIT_TCL_VARIABLE",
    "SQLITE_OMIT_TRACE",
    "SQLITE_USE_ALLOCA",
    "SQLITE_ENABLE_SESSION",
    "SQLITE_ENABLE_PREUPDATE_HOOK",
    "SQLITE_UNTESTABLE",
    "SQLITE_HAVE_ISNAN",
    "SQLITE_HAVE_LOCALTIME_R",
    "SQLITE_HAVE_LOCALTIME_S",
    "SQLITE_HAVE_MALLOC_USABLE_SIZE",
    "SQLITE_HAVE_STRCHRNUL",
    "SQLITE_ENABLE_BATCH_ATOMIC_WRITE",
]

def _compile_impl(ctx):
    output = ctx.actions.declare_file(ctx.label.name + "/libsqlite3.so")
    sysroot_files = ctx.attr._sysroot[DefaultInfo].files
    sysroot = ctx.file._clang.dirname + "/../sysroot"
    ctx.actions.run(
        executable = ctx.executable._clang,
        arguments = ["--target=" + ctx.attr.target, "--sysroot=" + sysroot, "-fuse-ld=lld", "-fPIC", "-shared", "-O2", "-Wl,-soname,libsqlite3.so"] + ["-D" + define for define in _DEFINES] + [ctx.file.src.path, "-lm", "-o", output.path],
        inputs = depset([ctx.file.src, ctx.file._linker], transitive = [sysroot_files]),
        outputs = [output],
        mnemonic = "SqliteAmalgamation",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([output]))]

sqlite3_compile = rule(
    implementation = _compile_impl,
    attrs = {
        "src": attr.label(allow_single_file = True, mandatory = True),
        "target": attr.string(mandatory = True),
        "_clang": attr.label(default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/clang"), executable = True, cfg = "exec", allow_single_file = True),
        "_linker": attr.label(default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/ld.lld"), allow_single_file = True),
        "_sysroot": attr.label(default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64/sysroot:all_files")),
    },
)
