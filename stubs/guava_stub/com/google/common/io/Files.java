package com.google.common.io;

import java.io.File;
import java.io.Writer;
import java.nio.charset.Charset;

/** Minimal stand-in for Guava's Files used by host build tools. */
public final class Files {
    private Files() {}

    public static Writer newWriter(File file, Charset charset) throws java.io.IOException {
        return java.nio.file.Files.newBufferedWriter(file.toPath(), charset);
    }
}
