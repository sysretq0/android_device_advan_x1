package com.google.common.base;

/** Minimal stand-in for Guava's Throwables used by host build tools. */
public final class Throwables {
    private Throwables() {}

    public static <X extends Throwable> void throwIfInstanceOf(
            Throwable throwable, Class<X> clazz) throws X {
        if (clazz.isInstance(throwable)) {
            throw clazz.cast(throwable);
        }
    }
}
