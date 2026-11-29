"""Expose the host Git executable as a repository file."""

visibility(["//"])

def _host_git_impl(rctx):
    git = rctx.which("git")
    if not git:
        fail("host Git is required to validate pub locks with git sources")
    rctx.symlink(git, "git")
    rctx.file("BUILD.bazel", "package(default_visibility = [\"//visibility:public\"])\nexports_files([\"git\"])\n")

host_git_repository = repository_rule(
    implementation = _host_git_impl,
    local = True,
)
