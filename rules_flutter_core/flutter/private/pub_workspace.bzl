"""Analysis-time selection of files for a pub workspace member."""

visibility(["//flutter"])

PubWorkspaceInfo = provider(
    doc = "Selected pub files for a workspace root and its members.",
    fields = {
        "members": "dict of member path to a struct with `debug`, `release` and `path_deps` File fields.",
        "root": "A struct with `debug`, `release` and `path_deps` File fields for the workspace root.",
    },
)

def _pub_workspace_impl(ctx):
    members = {}
    for i, path in enumerate(ctx.attr.member_paths):
        members[path] = struct(
            debug = ctx.files.member_debug[i],
            release = ctx.files.member_release[i],
            path_deps = ctx.files.member_path_deps[i],
        )
    return [PubWorkspaceInfo(
        members = members,
        root = struct(
            debug = ctx.file.root_debug,
            release = ctx.file.root_release,
            path_deps = ctx.file.root_path_deps,
        ),
    )]

pub_workspace = rule(
    implementation = _pub_workspace_impl,
    doc = """Selects each workspace member's and the root's debug and release registrants and path-dependency files.

Provides PubWorkspaceInfo. Each member's files are read from the position of its path in member_paths.""",
    attrs = {
        "member_paths": attr.string_list(
            doc = "The workspace member paths, relative to the workspace root. The member_ lists below are parallel to it.",
        ),
        "member_debug": attr.label_list(
            allow_files = [".dart"],
            doc = "The debug plugin registrant of each member, in member_paths order.",
        ),
        "member_release": attr.label_list(
            allow_files = [".dart"],
            doc = "The release plugin registrant of each member, in member_paths order.",
        ),
        "member_path_deps": attr.label_list(
            allow_files = [".json"],
            doc = "The path-dependency JSON file of each member, in member_paths order.",
        ),
        "root_debug": attr.label(
            allow_single_file = [".dart"],
            mandatory = True,
            doc = "The debug plugin registrant of the workspace root.",
        ),
        "root_release": attr.label(
            allow_single_file = [".dart"],
            mandatory = True,
            doc = "The release plugin registrant of the workspace root.",
        ),
        "root_path_deps": attr.label(
            allow_single_file = [".json"],
            mandatory = True,
            doc = "The path-dependency JSON file of the workspace root.",
        ),
    },
)

def _pub_workspace_file_impl(ctx):
    workspace = ctx.attr.workspace[PubWorkspaceInfo]
    selected = workspace.members.get(ctx.label.package, workspace.root)
    return [DefaultInfo(files = depset([getattr(selected, ctx.attr.file)]))]

pub_workspace_file = rule(
    implementation = _pub_workspace_file_impl,
    attrs = {
        "workspace": attr.label(mandatory = True, providers = [PubWorkspaceInfo]),
        "file": attr.string(mandatory = True, values = ["debug", "release"]),
    },
)
