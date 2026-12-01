package com.google.common.collect;

import java.util.ArrayList;

/** Minimal stand-in for Guava's ImmutableList used by host build tools. */
public class ImmutableList<E> extends ArrayList<E> {
    private static final long serialVersionUID = 1L;

    public static <E> Builder<E> builder() {
        return new Builder<>();
    }

    public static final class Builder<E> {
        private final ArrayList<E> items = new ArrayList<>();

        public Builder<E> add(E item) {
            items.add(item);
            return this;
        }

        public ImmutableList<E> build() {
            ImmutableList<E> result = new ImmutableList<>();
            result.addAll(items);
            return result;
        }
    }
}
