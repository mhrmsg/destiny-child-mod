package com.dcmod.installer;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Multi-threaded HTTP Range chunk downloader with per-chunk persistent resume,
 * automatic multi-mirror failover, and strict SHA-256 verification.
 * Pure Java 8 + Android standard SDK (zero external dependencies).
 */
public class ParallelDownloader {
    public static final int CHUNK_SIZE = 4 * 1024 * 1024; // 4 MB per chunk

    public interface ProgressListener {
        void onProgress(long currentPartBytes, long partTotalBytes, double speedMBps, int activeThreads);
        void onStatus(String title, String detail);
        boolean isCancelled();
    }

    public static HttpURLConnection openConn(String urlStr, long rangeStart, long rangeEnd) throws IOException {
        String cur = urlStr;
        for (int hop = 0; hop < 8; hop++) {
            HttpURLConnection conn = (HttpURLConnection) new URL(cur).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(35000);
            conn.setRequestProperty("User-Agent", "DestinyChildInstaller/2.0");
            conn.setRequestProperty("Accept-Encoding", "identity");
            if (rangeStart >= 0 && rangeEnd >= rangeStart) {
                conn.setRequestProperty("Range", "bytes=" + rangeStart + "-" + rangeEnd);
            } else if (rangeStart > 0) {
                conn.setRequestProperty("Range", "bytes=" + rangeStart + "-");
            }
            int code = conn.getResponseCode();
            if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                String loc = conn.getHeaderField("Location");
                conn.disconnect();
                if (loc == null || loc.isEmpty()) {
                    throw new IOException("Empty redirect location");
                }
                cur = new URL(new URL(cur), loc).toString();
                continue;
            }
            return conn;
        }
        throw new IOException("Too many HTTP redirects");
    }

    public static boolean verifySha256(File f, String expectedHex, ProgressListener listener) throws Exception {
        if (expectedHex == null || expectedHex.isEmpty()) return true;
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] buf = new byte[131072];
        try (InputStream is = new BufferedInputStream(new FileInputStream(f), 131072)) {
            int n;
            while ((n = is.read(buf)) != -1) {
                if (listener != null && listener.isCancelled()) return false;
                md.update(buf, 0, n);
            }
        }
        StringBuilder sb = new StringBuilder(64);
        for (byte b : md.digest()) sb.append(String.format(Locale.US, "%02x", b));
        return sb.toString().equalsIgnoreCase(expectedHex);
    }

    public static void download(
            List<String> urls,
            File dst,
            long expectedSize,
            String expectedSha,
            int threads,
            ProgressListener listener
    ) throws Exception {
        if (urls == null || urls.isEmpty()) {
            throw new IOException("下载链接为空");
        }
        File metaFile = new File(dst.getParentFile(), dst.getName() + ".chunks");

        // Fast path: file already complete on disk (no pending .chunks marker)
        if (expectedSize > 0 && dst.exists() && dst.length() == expectedSize && !metaFile.exists()) {
            if (listener != null) listener.onStatus("正在校验本地已存在分包...", dst.getName() + " SHA-256 校验中");
            if (verifySha256(dst, expectedSha, listener)) {
                return;
            }
            dst.delete();
        }

        // Probe server Range support and resolve size if unknown
        boolean supportsRange = false;
        long resolvedSize = expectedSize;
        for (String u : urls) {
            try {
                HttpURLConnection probe = openConn(u, 0, 0);
                try {
                    int code = probe.getResponseCode();
                    if (code == 206) {
                        supportsRange = true;
                        if (resolvedSize <= 0) {
                            String cr = probe.getHeaderField("Content-Range");
                            if (cr != null && cr.contains("/")) {
                                String totStr = cr.substring(cr.lastIndexOf('/') + 1).trim();
                                if (!"*".equals(totStr)) {
                                    resolvedSize = Long.parseLong(totStr);
                                }
                            }
                        }
                        break;
                    } else if (code == 200 && resolvedSize <= 0) {
                        long cl = probe.getContentLengthLong();
                        if (cl > 0) resolvedSize = cl;
                    }
                } finally {
                    probe.disconnect();
                }
            } catch (Exception ignored) {
            }
        }

        int useThreads = Math.max(1, Math.min(16, threads));
        if (!supportsRange || resolvedSize < 2L * 1024L * 1024L || useThreads <= 1) {
            metaFile.delete();
            downloadSingle(urls, dst, resolvedSize, expectedSha, listener);
            return;
        }

        downloadChunkedParallel(urls, dst, metaFile, resolvedSize, expectedSha, useThreads, listener);
    }

    private static void downloadChunkedParallel(
            final List<String> urls,
            final File dst,
            final File metaFile,
            final long totalSize,
            final String expectedSha,
            final int threads,
            final ProgressListener listener
    ) throws Exception {
        final int numChunks = (int) ((totalSize + CHUNK_SIZE - 1L) / CHUNK_SIZE);
        final byte[] state = new byte[numChunks];
        boolean resumed = false;

        if (metaFile.exists() && dst.exists() && dst.length() == totalSize && metaFile.length() == numChunks + 8) {
            try (FileInputStream fis = new FileInputStream(metaFile)) {
                byte[] hdr = new byte[8];
                if (fis.read(hdr) == 8) {
                    long savedSize = bytesToLong(hdr);
                    if (savedSize == totalSize && fis.read(state) == numChunks) {
                        resumed = true;
                    }
                }
            } catch (Exception ignored) {
            }
        }

        if (!resumed) {
            for (int i = 0; i < numChunks; i++) state[i] = 0;
            File parent = dst.getParentFile();
            if (parent != null && !parent.exists()) parent.mkdirs();
            try (RandomAccessFile raf = new RandomAccessFile(dst, "rw")) {
                raf.setLength(totalSize);
            }
            saveChunkMeta(metaFile, totalSize, state);
        }

        final List<Integer> pending = new ArrayList<>();
        long alreadyDone = 0L;
        for (int i = 0; i < numChunks; i++) {
            long cLen = chunkLen(i, totalSize);
            if (state[i] == 1) {
                alreadyDone += cLen;
            } else {
                pending.add(i);
            }
        }

        if (!pending.isEmpty()) {
            final AtomicInteger queueIdx = new AtomicInteger(0);
            final AtomicLong downloadedBytes = new AtomicLong(alreadyDone);
            final AtomicInteger activeWorkers = new AtomicInteger(0);
            final AtomicBoolean failed = new AtomicBoolean(false);
            final AtomicReference<Exception> firstErr = new AtomicReference<>(null);
            final Object metaLock = new Object();

            int workerCount = Math.min(threads, pending.size());
            ExecutorService pool = Executors.newFixedThreadPool(workerCount);
            List<Future<?>> futures = new ArrayList<>(workerCount);

            // UI progress ticker thread
            final AtomicBoolean tickerStop = new AtomicBoolean(false);
            Thread ticker = new Thread(new Runnable() {
                @Override
                public void run() {
                    long lastTs = System.currentTimeMillis();
                    long lastBytes = downloadedBytes.get();
                    while (!tickerStop.get() && !failed.get() && (listener == null || !listener.isCancelled())) {
                        try { Thread.sleep(350); } catch (InterruptedException e) { break; }
                        long now = System.currentTimeMillis();
                        long cur = downloadedBytes.get();
                        double dt = Math.max(0.05, (now - lastTs) / 1000.0);
                        double mbps = ((cur - lastBytes) / 1048576.0) / dt;
                        if (listener != null) {
                            listener.onProgress(cur, totalSize, Math.max(0.0, mbps), activeWorkers.get());
                        }
                        lastTs = now;
                        lastBytes = cur;
                    }
                }
            }, "dc-dl-ticker");
            ticker.start();

            try {
                for (int w = 0; w < workerCount; w++) {
                    final int workerId = w;
                    futures.add(pool.submit(new Runnable() {
                        @Override
                        public void run() {
                            activeWorkers.incrementAndGet();
                            byte[] buf = new byte[65536];
                            try (RandomAccessFile raf = new RandomAccessFile(dst, "rw")) {
                                while (!failed.get() && (listener == null || !listener.isCancelled())) {
                                    int pos = queueIdx.getAndIncrement();
                                    if (pos >= pending.size()) break;
                                    int chunkIdx = pending.get(pos);
                                    long start = (long) chunkIdx * CHUNK_SIZE;
                                    long len = chunkLen(chunkIdx, totalSize);
                                    long end = start + len - 1L;

                                    downloadOneChunkWithRetry(
                                            urls, raf, start, end, len, buf,
                                            workerId, downloadedBytes, failed, listener
                                    );
                                    if (failed.get() || (listener != null && listener.isCancelled())) break;

                                    synchronized (metaLock) {
                                        state[chunkIdx] = 1;
                                        saveChunkMeta(metaFile, totalSize, state);
                                    }
                                }
                            } catch (Exception e) {
                                firstErr.compareAndSet(null, e);
                                failed.set(true);
                            } finally {
                                activeWorkers.decrementAndGet();
                            }
                        }
                    }));
                }

                for (Future<?> f : futures) {
                    try {
                        f.get();
                    } catch (Exception e) {
                        firstErr.compareAndSet(null, e);
                        failed.set(true);
                    }
                }
            } finally {
                tickerStop.set(true);
                ticker.interrupt();
                pool.shutdownNow();
            }

            if (listener != null && listener.isCancelled()) {
                return;
            }
            if (failed.get()) {
                Exception err = firstErr.get();
                throw (err != null ? err : new IOException("多线程下载失败"));
            }
        }

        // Verify exact size & SHA-256
        if (dst.length() != totalSize) {
            throw new IOException("分包大小不匹配 (" + dst.length() + " != " + totalSize + ")");
        }
        if (expectedSha != null && !expectedSha.isEmpty()) {
            if (listener != null) listener.onStatus("正在校验分包完整性...", dst.getName() + " SHA-256 校验中");
            if (!verifySha256(dst, expectedSha, listener)) {
                dst.delete();
                metaFile.delete();
                throw new IOException("SHA-256 校验失败，已清理损坏缓存，请重试");
            }
        }
        metaFile.delete();
    }

    private static void downloadOneChunkWithRetry(
            List<String> urls,
            RandomAccessFile raf,
            long start,
            long end,
            long expectedLen,
            byte[] buf,
            int workerId,
            AtomicLong downloadedBytes,
            AtomicBoolean failed,
            ProgressListener listener
    ) throws Exception {
        Exception lastErr = null;
        int maxAttempts = Math.max(5, urls.size() * 3);
        for (int attempt = 0; attempt < maxAttempts; attempt++) {
            if (failed.get() || (listener != null && listener.isCancelled())) return;
            String url = urls.get((attempt + (attempt > 0 ? workerId : 0)) % urls.size());
            long writtenThisTry = 0L;
            try {
                HttpURLConnection conn = openConn(url, start, end);
                try {
                    int code = conn.getResponseCode();
                    if (code != 206) {
                        throw new IOException("HTTP " + code + " on Range " + start + "-" + end);
                    }
                    raf.seek(start);
                    try (InputStream is = new BufferedInputStream(conn.getInputStream(), 65536)) {
                        int n;
                        while (writtenThisTry < expectedLen && (n = is.read(buf, 0, (int) Math.min(buf.length, expectedLen - writtenThisTry))) != -1) {
                            if (failed.get() || (listener != null && listener.isCancelled())) {
                                downloadedBytes.addAndGet(-writtenThisTry);
                                return;
                            }
                            raf.write(buf, 0, n);
                            writtenThisTry += n;
                            downloadedBytes.addAndGet(n);
                        }
                    }
                } finally {
                    conn.disconnect();
                }
                if (writtenThisTry != expectedLen) {
                    downloadedBytes.addAndGet(-writtenThisTry);
                    throw new IOException("分片字节不完整 (" + writtenThisTry + "/" + expectedLen + ")");
                }
                return;
            } catch (Exception e) {
                if (writtenThisTry > 0 && writtenThisTry < expectedLen) {
                    downloadedBytes.addAndGet(-writtenThisTry);
                }
                lastErr = e;
                try { Thread.sleep(Math.min(4000L, 600L * (attempt + 1))); } catch (InterruptedException ie) { return; }
            }
        }
        throw (lastErr != null ? lastErr : new IOException("分片下载失败"));
    }

    private static void downloadSingle(
            List<String> urls,
            File dst,
            long expectedSize,
            String expectedSha,
            ProgressListener listener
    ) throws Exception {
        Exception lastErr = null;
        for (int attempt = 0; attempt < Math.max(5, urls.size() * 2); attempt++) {
            if (listener != null && listener.isCancelled()) return;
            String url = urls.get(attempt % urls.size());
            try {
                long existing = dst.exists() ? dst.length() : 0L;
                if (expectedSize > 0 && existing > expectedSize) {
                    dst.delete();
                    existing = 0L;
                }
                if (expectedSize > 0 && existing == expectedSize) {
                    if (verifySha256(dst, expectedSha, listener)) return;
                    dst.delete();
                    existing = 0L;
                }
                HttpURLConnection conn = openConn(url, existing, -1);
                try {
                    int code = conn.getResponseCode();
                    if (code == 416) {
                        dst.delete();
                        continue;
                    }
                    if (code != 200 && code != 206) throw new IOException("HTTP " + code);
                    boolean append = (code == 206 && existing > 0);
                    if (!append) existing = 0L;
                    long totalForPart = expectedSize > 0 ? expectedSize : Math.max(1L, conn.getContentLengthLong() + existing);

                    File parent = dst.getParentFile();
                    if (parent != null && !parent.exists()) parent.mkdirs();
                    try (InputStream is = new BufferedInputStream(conn.getInputStream(), 65536);
                         RandomAccessFile raf = new RandomAccessFile(dst, "rw")) {
                        if (append) raf.seek(existing); else raf.setLength(0);
                        byte[] buf = new byte[65536];
                        long cur = existing;
                        long lastTs = System.currentTimeMillis();
                        long lastB = cur;
                        int n;
                        while ((n = is.read(buf)) != -1) {
                            if (listener != null && listener.isCancelled()) return;
                            raf.write(buf, 0, n);
                            cur += n;
                            long now = System.currentTimeMillis();
                            if (now - lastTs >= 350) {
                                double mbps = ((cur - lastB) / 1048576.0) / Math.max(0.05, (now - lastTs) / 1000.0);
                                if (listener != null) listener.onProgress(cur, totalForPart, mbps, 1);
                                lastTs = now;
                                lastB = cur;
                            }
                        }
                    }
                } finally {
                    conn.disconnect();
                }
                if (expectedSize > 0 && dst.length() != expectedSize) {
                    throw new IOException("下载字节不完整，准备断点续传");
                }
                if (expectedSha != null && !expectedSha.isEmpty()) {
                    if (listener != null) listener.onStatus("正在校验分包...", dst.getName() + " SHA-256");
                    if (!verifySha256(dst, expectedSha, listener)) {
                        dst.delete();
                        throw new IOException("SHA-256 校验失败");
                    }
                }
                return;
            } catch (Exception e) {
                lastErr = e;
                try { Thread.sleep(1000L * (attempt + 1)); } catch (InterruptedException ie) { return; }
            }
        }
        throw (lastErr != null ? lastErr : new IOException("单线程下载失败"));
    }

    private static long chunkLen(int idx, long totalSize) {
        long start = (long) idx * CHUNK_SIZE;
        return Math.min(CHUNK_SIZE, totalSize - start);
    }

    private static void saveChunkMeta(File metaFile, long totalSize, byte[] state) throws IOException {
        File tmp = new File(metaFile.getParentFile(), metaFile.getName() + ".tmp");
        try (FileOutputStream fos = new FileOutputStream(tmp)) {
            fos.write(longToBytes(totalSize));
            fos.write(state);
        }
        tmp.renameTo(metaFile);
    }

    private static byte[] longToBytes(long v) {
        byte[] b = new byte[8];
        for (int i = 7; i >= 0; i--) {
            b[i] = (byte) (v & 0xFF);
            v >>= 8;
        }
        return b;
    }

    private static long bytesToLong(byte[] b) {
        long v = 0;
        for (int i = 0; i < 8; i++) {
            v = (v << 8) | (b[i] & 0xFFL);
        }
        return v;
    }
}
