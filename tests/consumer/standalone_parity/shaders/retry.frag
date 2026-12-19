uniform Data {
  vec4 foo;
} data;
out vec4 fragColor;
void main() {
  fragColor = data.foo;
}
