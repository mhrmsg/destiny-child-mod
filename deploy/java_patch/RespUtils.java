package com.destinychild.utils;

import cn.hutool.http.ContentType;
import cn.hutool.http.Header;
import cn.hutool.json.JSONConfig;
import cn.hutool.json.JSONUtil;
import jakarta.servlet.ServletOutputStream;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.Base64;
import java.util.Map;
import java.util.logging.Logger;

/**
 * Fix for running Spring Boot behind Nginx / Cloudflare Tunnel:
 * Replaces manual `Transfer-Encoding: chunked` header (which collided with Tomcat's
 * automatic HTTP/1.1 Transfer-Encoding header and caused Nginx 502 Bad Gateway)
 * with explicit `response.setContentLength(resultBytes.length)`.
 */
public class RespUtils {
    private static final Logger log = Logger.getLogger(RespUtils.class.getName());
    private static Base64.Encoder encoder = Base64.getEncoder();
    private static byte[] keyDefault = "25a03a9143fedb53dfaceae170b460e9".getBytes();

    public static byte[] encodeStr2Byte(String str) {
        byte[] bytes = str.getBytes();
        for (int i = 0; i < bytes.length; i++) {
            bytes[i] = (byte) (bytes[i] ^ keyDefault[i % keyDefault.length]);
        }
        return encoder.encode(bytes);
    }

    public static byte[] encodeStr2ByteByKey(String str, String key) {
        byte[] bytes = str.getBytes();
        byte[] keys = key.getBytes();
        for (int i = 0; i < bytes.length; i++) {
            bytes[i] = (byte) (bytes[i] ^ keys[i % keys.length]);
        }
        return encoder.encode(bytes);
    }

    public static void respMap2Json(HttpServletResponse response, Map<String, Object> resultMap) throws IOException {
        String resultJson = JSONUtil.toJsonStr(resultMap);
        log.info("--请求结果 不需要加密:" + resultJson);
        if (response != null) {
            respResult(response, resultJson.getBytes());
        }
    }

    public static void respMap2JsonEncode(HttpServletResponse response, Map<String, Object> resultMap) throws IOException {
        JSONConfig config = new JSONConfig();
        config.setIgnoreNullValue(false);
        String resultJson = JSONUtil.toJsonStr(resultMap, config);
        log.info("--请求结果 加密前:" + resultJson);
        byte[] resultBytes = encodeStr2Byte(resultJson);
        String replaceResultJson = new String(resultBytes).replaceAll("/", " /");
        resultBytes = replaceResultJson.getBytes();
        if (response != null) {
            respResult(response, resultBytes);
        }
    }

    public static void respResult(HttpServletResponse response, byte[] resultBytes) throws IOException {
        response.setContentType(ContentType.JSON.getValue());
        response.setContentLength(resultBytes.length);
        response.setHeader(Header.PRAGMA.getValue(), "no-cache");
        response.setHeader(Header.CACHE_CONTROL.getValue(), "no-cache,must-revalidate");
        ServletOutputStream outputStream = response.getOutputStream();
        outputStream.write(resultBytes);
        outputStream.flush();
        outputStream.close();
    }
}
