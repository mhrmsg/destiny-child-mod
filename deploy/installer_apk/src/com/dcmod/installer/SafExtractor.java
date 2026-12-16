package com.dcmod.installer;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Optional Storage Access Framework (SAF) extractor for Android 11-13 devices
 * that grant a tree URI for Android/data/com.NextFloor.DestinyChild/files.
 * Caches folder document URIs so tens of thousands of voice files extract fast.
 */
public class SafExtractor {
    public interface Callback {
        void onFileExtracted(int count);
        boolean isCancelled();
    }

    private final ContentResolver cr;
    private final Uri treeUri;
    private final Uri rootDocUri;
    private final Map<String, Uri> dirCache = new HashMap<>();

    public SafExtractor(ContentResolver cr, Uri treeUri) {
        this.cr = cr;
        this.treeUri = treeUri;
        String docId = DocumentsContract.getTreeDocumentId(treeUri);
        this.rootDocUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, docId);
        dirCache.put("", rootDocUri);
    }

    public boolean probeWrite() {
        try {
            Uri existing = findChild(rootDocUri, ".dc_saf_probe");
            if (existing != null) {
                DocumentsContract.deleteDocument(cr, existing);
            }
            Uri probe = DocumentsContract.createDocument(cr, rootDocUri, "application/octet-stream", ".dc_saf_probe");
            if (probe == null) return false;
            try (OutputStream os = cr.openOutputStream(probe, "w")) {
                if (os == null) return false;
                os.write('1');
            }
            DocumentsContract.deleteDocument(cr, probe);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    public void writeTextFile(String name, String content) throws IOException {
        Uri existing = findChild(rootDocUri, name);
        Uri target = existing;
        if (target == null) {
            target = DocumentsContract.createDocument(cr, rootDocUri, "text/plain", name);
        }
        if (target == null) throw new IOException("SAF 无法创建 " + name);
        try (OutputStream os = cr.openOutputStream(target, "wt")) {
            if (os == null) throw new IOException("SAF 无法写入 " + name);
            os.write(content.getBytes(StandardCharsets.UTF_8));
        }
    }

    public int extractZip(File zipFile, Callback cb) throws IOException {
        byte[] buf = new byte[65536];
        int count = 0;
        try (ZipInputStream zis = new ZipInputStream(new BufferedInputStream(new FileInputStream(zipFile), 131072))) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (cb != null && cb.isCancelled()) return count;
                String name = entry.getName().replace('\\', '/');
                while (name.startsWith("/")) name = name.substring(1);
                if (name.isEmpty() || name.contains("..")) {
                    zis.closeEntry();
                    continue;
                }
                if (entry.isDirectory()) {
                    ensureDir(name.endsWith("/") ? name.substring(0, name.length() - 1) : name);
                } else {
                    int slash = name.lastIndexOf('/');
                    String parentRel = slash > 0 ? name.substring(0, slash) : "";
                    String baseName = slash >= 0 ? name.substring(slash + 1) : name;
                    Uri parentUri = ensureDir(parentRel);
                    Uri fileUri = findChild(parentUri, baseName);
                    if (fileUri == null) {
                        fileUri = DocumentsContract.createDocument(cr, parentUri, "application/octet-stream", baseName);
                    }
                    if (fileUri == null) {
                        throw new IOException("SAF 无法创建文件: " + name);
                    }
                    try (OutputStream rawOs = cr.openOutputStream(fileUri, "wt");
                         BufferedOutputStream bos = new BufferedOutputStream(rawOs, 65536)) {
                        int n;
                        while ((n = zis.read(buf)) != -1) {
                            bos.write(buf, 0, n);
                        }
                    }
                    count++;
                    if (cb != null && (count % 25 == 0)) {
                        cb.onFileExtracted(count);
                    }
                }
                zis.closeEntry();
            }
        }
        return count;
    }

    private Uri ensureDir(String relPath) throws IOException {
        if (relPath == null || relPath.isEmpty()) return rootDocUri;
        Uri cached = dirCache.get(relPath);
        if (cached != null) return cached;

        int slash = relPath.lastIndexOf('/');
        String parentPath = slash > 0 ? relPath.substring(0, slash) : "";
        String seg = slash >= 0 ? relPath.substring(slash + 1) : relPath;
        Uri parentUri = ensureDir(parentPath);

        Uri child = findChild(parentUri, seg);
        if (child == null) {
            child = DocumentsContract.createDocument(cr, parentUri, DocumentsContract.Document.MIME_TYPE_DIR, seg);
        }
        if (child == null) {
            throw new IOException("SAF 无法创建目录: " + relPath);
        }
        dirCache.put(relPath, child);
        return child;
    }

    private Uri findChild(Uri parentDocUri, String displayName) {
        String parentId = DocumentsContract.getDocumentId(parentDocUri);
        Uri childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, parentId);
        String[] proj = new String[]{
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME
        };
        try (Cursor c = cr.query(childrenUri, proj, null, null, null)) {
            if (c != null) {
                while (c.moveToNext()) {
                    if (displayName.equals(c.getString(1))) {
                        return DocumentsContract.buildDocumentUriUsingTree(treeUri, c.getString(0));
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return null;
    }
}
