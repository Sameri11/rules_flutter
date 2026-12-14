// Standalone assets never run this hook: an empty = True recipe covers it.
void main(List<String> args) {
  throw StateError('hook_package has no native assets to build');
}
