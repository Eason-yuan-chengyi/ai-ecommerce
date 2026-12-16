package ltd.newbee.mall.controller.agent;

import com.fasterxml.jackson.databind.ObjectMapper;
import ltd.newbee.mall.common.Constants;
import ltd.newbee.mall.controller.vo.NewBeeMallUserVO;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.*;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;

import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * 前端 AI 客服网关控制器：自动注入登录态用户身份，支持 SSE 流式透传、7天历史会话恢复与多模态工具代理
 */
@RestController
@RequestMapping("/api/agent")
public class AgentProxyController {

    private static final String PYTHON_AGENT_BASE = "http://127.0.0.1:8001";
    private final ObjectMapper objectMapper = new ObjectMapper();

    private RestTemplate createRestTemplate() {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(10000);
        factory.setReadTimeout(90000);
        return new RestTemplate(factory);
    }

    private String resolveUserKey(HttpSession session) {
        NewBeeMallUserVO user = (NewBeeMallUserVO) session.getAttribute(Constants.MALL_USER_SESSION_KEY);
        if (user != null && user.getUserId() != null) {
            return "user_" + user.getUserId();
        }
        return "guest_" + session.getId();
    }

    @PostMapping("/chat")
    public ResponseEntity<String> chat(@RequestBody Map<String, Object> body, HttpSession session) {
        NewBeeMallUserVO user = (NewBeeMallUserVO) session.getAttribute(Constants.MALL_USER_SESSION_KEY);
        Map<String, Object> payload = new HashMap<>();
        payload.put("message", body.getOrDefault("message", ""));
        payload.put("user_key", resolveUserKey(session));
        payload.put("user_id", user != null ? user.getUserId() : null);
        payload.put("nick_name", user != null ? user.getNickName() : "游客");

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        try {
            ResponseEntity<String> resp = createRestTemplate().postForEntity(
                    PYTHON_AGENT_BASE + "/agent/chat", new HttpEntity<>(payload, headers), String.class);
            return ResponseEntity.status(resp.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(resp.getBody());
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body("{\"reply\":\"当前咨询人数较多，请稍后再试。\"}");
        }
    }

    /**
     * SSE 流式对话透传：零缓冲逐块 flush 到浏览器
     */
    @PostMapping(value = "/chat/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public StreamingResponseBody chatStream(@RequestBody Map<String, Object> body,
                                            HttpSession session,
                                            HttpServletResponse response) {
        NewBeeMallUserVO user = (NewBeeMallUserVO) session.getAttribute(Constants.MALL_USER_SESSION_KEY);
        Map<String, Object> payload = new HashMap<>();
        payload.put("message", body.getOrDefault("message", ""));
        payload.put("user_key", resolveUserKey(session));
        payload.put("user_id", user != null ? user.getUserId() : null);
        payload.put("nick_name", user != null ? user.getNickName() : "游客");

        response.setHeader("Cache-Control", "no-cache");
        response.setHeader("X-Accel-Buffering", "no");
        response.setCharacterEncoding("UTF-8");

        return outputStream -> {
            HttpURLConnection conn = null;
            try {
                byte[] jsonBytes = objectMapper.writeValueAsBytes(payload);
                URL url = new URL(PYTHON_AGENT_BASE + "/agent/chat/stream");
                conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(90000);
                conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(jsonBytes);
                    os.flush();
                }
                try (InputStream is = conn.getInputStream()) {
                    byte[] buf = new byte[512];
                    int len;
                    while ((len = is.read(buf)) != -1) {
                        outputStream.write(buf, 0, len);
                        outputStream.flush();
                    }
                }
            } catch (Exception e) {
                String fallback = "data: {\"type\":\"delta\",\"content\":\"当前咨询人数较多，请稍后再试。\"}\n\ndata: {\"type\":\"done\",\"recommended_goods\":[]}\n\n";
                outputStream.write(fallback.getBytes(StandardCharsets.UTF_8));
                outputStream.flush();
            } finally {
                if (conn != null) conn.disconnect();
            }
        };
    }

    /**
     * 获取登录用户近 7 天会话历史（未登录返回空列表）
     */
    @GetMapping("/history")
    public ResponseEntity<String> getHistory(HttpSession session) {
        String userKey = resolveUserKey(session);
        if (!userKey.startsWith("user_")) {
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body("{\"history\":[]}");
        }
        try {
            ResponseEntity<String> resp = createRestTemplate().getForEntity(
                    PYTHON_AGENT_BASE + "/agent/history/" + userKey, String.class);
            return ResponseEntity.status(resp.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(resp.getBody());
        } catch (Exception e) {
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body("{\"history\":[]}");
        }
    }

    @GetMapping("/profile")
    public ResponseEntity<String> getProfile(HttpSession session) {
        String userKey = resolveUserKey(session);
        try {
            ResponseEntity<String> resp = createRestTemplate().getForEntity(
                    PYTHON_AGENT_BASE + "/agent/profile/" + userKey, String.class);
            return ResponseEntity.status(resp.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(resp.getBody());
        } catch (Exception e) {
            return ResponseEntity.ok("{\"profile\":{},\"total_turns\":0,\"short_term_window\":5}");
        }
    }

    @PostMapping("/ocr")
    public ResponseEntity<String> ocr(@RequestParam("file") MultipartFile file) {
        try {
            MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
            final String filename = file.getOriginalFilename() != null ? file.getOriginalFilename() : "upload.png";
            ByteArrayResource resource = new ByteArrayResource(file.getBytes()) {
                @Override
                public String getFilename() {
                    return filename;
                }
            };
            body.add("file", resource);
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.MULTIPART_FORM_DATA);
            ResponseEntity<String> resp = createRestTemplate().postForEntity(
                    PYTHON_AGENT_BASE + "/agent/ocr", new HttpEntity<>(body, headers), String.class);
            return ResponseEntity.status(resp.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(resp.getBody());
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body("{\"error\":\"图片识别失败\"}");
        }
    }

    @PostMapping("/asr")
    public ResponseEntity<String> asr(@RequestParam("file") MultipartFile file) {
        try {
            MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
            final String filename = file.getOriginalFilename() != null ? file.getOriginalFilename() : "voice.wav";
            ByteArrayResource resource = new ByteArrayResource(file.getBytes()) {
                @Override
                public String getFilename() {
                    return filename;
                }
            };
            body.add("file", resource);
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.MULTIPART_FORM_DATA);
            ResponseEntity<String> resp = createRestTemplate().postForEntity(
                    PYTHON_AGENT_BASE + "/agent/asr", new HttpEntity<>(body, headers), String.class);
            return ResponseEntity.status(resp.getStatusCode())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(resp.getBody());
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body("{\"error\":\"语音识别失败\"}");
        }
    }

    @PostMapping("/tts")
    public ResponseEntity<byte[]> tts(@RequestBody Map<String, Object> body) {
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);
            ResponseEntity<byte[]> resp = createRestTemplate().postForEntity(
                    PYTHON_AGENT_BASE + "/agent/tts", new HttpEntity<>(body, headers), byte[].class);
            HttpHeaders outHeaders = new HttpHeaders();
            outHeaders.setContentType(MediaType.parseMediaType("audio/wav"));
            return new ResponseEntity<>(resp.getBody(), outHeaders, resp.getStatusCode());
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).build();
        }
    }
}
