"""Expose the host Git executable as a repository file."""

visibility(["//"])

def _host_git_impl(rctx):
    git = rctx.which("git")
    if git:
        rctx.symlink(git, "git")
    else:
        rctx.file(
            "git",
            "#!/bin/sh\nprintf '%s\\n' 'host Git is required to validate pub locks with git sources' >&2\nexit 1\n",
            executable = True,
        )
    rctx.file("BUILD.bazel", "package(default_visibility = [\"//visibility:public\"])\nexports_files([\"git\"])\n")

host_git_repository = repository_rule(
    implementation = _host_git_impl,
    local = True,
)
