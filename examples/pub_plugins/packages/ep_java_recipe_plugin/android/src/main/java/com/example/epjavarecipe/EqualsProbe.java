package com.example.epjavarecipe;

public final class EqualsProbe {
  @Override
  public boolean equals(Object other) {
    return other instanceof EqualsProbe;
  }
}
