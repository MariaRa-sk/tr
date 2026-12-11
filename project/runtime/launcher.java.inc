  private static ImmutableIntArray $parseArray(java.lang.String text) {
    java.lang.String input = text.trim();
    if (!input.startsWith("[") || !input.endsWith("]")) {
      throw new java.lang.IllegalArgumentException("expected an array like [1,2,3]");
    }
    java.lang.String elements = input.substring(1, input.length() - 1).trim();
    if (elements.isEmpty()) {
      return ImmutableIntArray.of();
    }
    java.lang.String[] parts = elements.split(",", -1);
    int[] values = new int[parts.length];
    for (int i = 0; i < parts.length; i++) {
      values[i] = java.lang.Integer.parseInt(parts[i].trim());
    }
    return ImmutableIntArray.copyOf(values);
  }

  private static int[] $elements(ImmutableIntArray value) {
    int[] elements = new int[value.length()];
    for (int i = 0; i < elements.length; i++) {
      elements[i] = value.get(i);
    }
    return elements;
  }

  private static ImmutableIntArray $copyArray(ImmutableIntArray value) {
    return ImmutableIntArray.copyOf($elements(value));
  }

  private static java.lang.String $formatArray(ImmutableIntArray value) {
    return java.util.Arrays.toString($elements(value));
  }

  private static boolean $arrayEquals(ImmutableIntArray left, ImmutableIntArray right) {
    if (left.length() != right.length()) {
      return false;
    }
    for (int i = 0; i < left.length(); i++) {
      if (left.get(i) != right.get(i)) {
        return false;
      }
    }
    return true;
  }

  private static boolean $parseBool(java.lang.String text) {
    if ("true".equals(text)) {
      return true;
    }
    if ("false".equals(text)) {
      return false;
    }
    throw new java.lang.IllegalArgumentException("expected true or false");
  }

  private static int $divide(int left, int right) {
    return left / right;
  }

  private static void $expectArity(java.lang.String function, int expected, int actual) {
    if (actual != expected) {
      throw new java.lang.IllegalArgumentException(
          function + " expects " + expected + " argument(s), got " + actual
      );
    }
  }
