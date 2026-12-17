"""Build the link fixture's per-ABI input archive."""

def _fixture_compile_impl(ctx):
    output = ctx.actions.declare_file(ctx.label.name + "/liblink_fixture.a")
    obj = ctx.actions.declare_file(ctx.label.name + "/fixture.o")
    ctx.actions.run_shell(
        command = '"$1" --target="$4" -fPIC -ffunction-sections -fdata-sections -c "$5" -o "$6"; "$2" rcs "$7" "$6"',
        arguments = [ctx.executable._clang.path, ctx.executable._ar.path, "unused", ctx.attr.target, ctx.file.src.path, obj.path, output.path],
        inputs = [ctx.file.src],
        tools = [ctx.executable._clang, ctx.executable._ar],
        outputs = [output, obj],
        mnemonic = "FixtureNativeCompile",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([output]))]

fixture_compile = rule(
    implementation = _fixture_compile_impl,
    attrs = {
        "src": attr.label(allow_single_file = True, mandatory = True),
        "target": attr.string(mandatory = True),
        "_clang": attr.label(default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/clang"), executable = True, cfg = "exec", allow_single_file = True),
        "_ar": attr.label(default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/llvm-ar"), executable = True, cfg = "exec", allow_single_file = True),
    },
)
