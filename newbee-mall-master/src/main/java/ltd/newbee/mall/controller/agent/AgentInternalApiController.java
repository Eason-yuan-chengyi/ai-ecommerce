package ltd.newbee.mall.controller.agent;

import ltd.newbee.mall.common.Constants;
import ltd.newbee.mall.common.IndexConfigTypeEnum;
import ltd.newbee.mall.common.NewBeeMallOrderStatusEnum;
import ltd.newbee.mall.controller.vo.NewBeeMallIndexConfigGoodsVO;
import ltd.newbee.mall.controller.vo.NewBeeMallOrderItemVO;
import ltd.newbee.mall.controller.vo.NewBeeMallSearchGoodsVO;
import ltd.newbee.mall.entity.NewBeeMallGoods;
import ltd.newbee.mall.entity.NewBeeMallOrder;
import ltd.newbee.mall.entity.NewBeeMallShoppingCartItem;
import ltd.newbee.mall.service.NewBeeMallGoodsService;
import ltd.newbee.mall.service.NewBeeMallIndexConfigService;
import ltd.newbee.mall.service.NewBeeMallOrderService;
import ltd.newbee.mall.service.NewBeeMallShoppingCartService;
import ltd.newbee.mall.util.PageQueryUtil;
import ltd.newbee.mall.util.PageResult;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.util.StringUtils;
import org.springframework.web.bind.annotation.*;

import java.text.SimpleDateFormat;
import java.util.*;

/**
 * 供 Python ReAct Agent 工具层调用的内部电商业务接口
 */
@RestController
@RequestMapping("/api/internal/agent")
public class AgentInternalApiController {

    @Autowired
    private NewBeeMallGoodsService goodsService;

    @Autowired
    private NewBeeMallIndexConfigService indexConfigService;

    @Autowired
    private NewBeeMallOrderService orderService;

    @Autowired
    private NewBeeMallShoppingCartService shoppingCartService;

    /**
     * 商品检索（支持关键词 + 价格区间过滤，返回可购买商品列表）
     */
    @GetMapping("/goods/search")
    public Map<String, Object> searchGoods(
            @RequestParam(value = "keyword", required = false, defaultValue = "") String keyword,
            @RequestParam(value = "minPrice", required = false) Integer minPrice,
            @RequestParam(value = "maxPrice", required = false) Integer maxPrice,
            @RequestParam(value = "limit", required = false, defaultValue = "6") Integer limit) {
        Map<String, Object> params = new HashMap<>();
        params.put("page", 1);
        params.put("limit", 40);
        params.put("goodsSellStatus", Constants.SELL_STATUS_UP);
        if (StringUtils.hasText(keyword)) {
            params.put("keyword", keyword.trim());
        }
        PageQueryUtil pageUtil = new PageQueryUtil(params);
        PageResult pageResult = goodsService.searchNewBeeMallGoods(pageUtil);

        List<Map<String, Object>> items = new ArrayList<>();
        if (pageResult != null && pageResult.getList() != null) {
            for (Object obj : pageResult.getList()) {
                if (obj instanceof NewBeeMallSearchGoodsVO) {
                    NewBeeMallSearchGoodsVO vo = (NewBeeMallSearchGoodsVO) obj;
                    int price = vo.getSellingPrice() == null ? 0 : vo.getSellingPrice();
                    if (minPrice != null && price < minPrice) continue;
                    if (maxPrice != null && price > maxPrice) continue;
                    Map<String, Object> item = new LinkedHashMap<>();
                    item.put("goodsId", vo.getGoodsId());
                    item.put("goodsName", vo.getGoodsName());
                    item.put("goodsIntro", vo.getGoodsIntro());
                    item.put("goodsCoverImg", vo.getGoodsCoverImg());
                    item.put("sellingPrice", price);
                    item.put("detailUrl", "/goods/detail/" + vo.getGoodsId());
                    items.add(item);
                    if (items.size() >= Math.min(limit, 10)) break;
                }
            }
        }
        Map<String, Object> resp = new LinkedHashMap<>();
        resp.put("count", items.size());
        resp.put("items", items);
        return resp;
    }

    /**
     * 商品详情查询（库存、原价、售价、卖点）
     */
    @GetMapping("/goods/{goodsId}")
    public Map<String, Object> getGoodsDetail(@PathVariable("goodsId") Long goodsId) {
        Map<String, Object> resp = new LinkedHashMap<>();
        NewBeeMallGoods goods = goodsService.getNewBeeMallGoodsById(goodsId);
        if (goods == null) {
            resp.put("found", false);
            resp.put("message", "未找到该商品");
            return resp;
        }
        resp.put("found", true);
        resp.put("goodsId", goods.getGoodsId());
        resp.put("goodsName", goods.getGoodsName());
        resp.put("goodsIntro", goods.getGoodsIntro());
        resp.put("goodsCoverImg", goods.getGoodsCoverImg());
        resp.put("originalPrice", goods.getOriginalPrice());
        resp.put("sellingPrice", goods.getSellingPrice());
        resp.put("stockNum", goods.getStockNum());
        resp.put("tag", goods.getTag());
        resp.put("onSale", goods.getGoodsSellStatus() != null && goods.getGoodsSellStatus() == Constants.SELL_STATUS_UP);
        resp.put("detailUrl", "/goods/detail/" + goods.getGoodsId());
        return resp;
    }

    /**
     * 获取商城热销/新品/推荐好物池（用于个性化推荐兜底）
     */
    @GetMapping("/goods/hot")
    public Map<String, Object> getHotGoods() {
        List<NewBeeMallIndexConfigGoodsVO> hot = indexConfigService.getConfigGoodsesForIndex(
                IndexConfigTypeEnum.INDEX_GOODS_HOT.getType(), 4);
        List<NewBeeMallIndexConfigGoodsVO> news = indexConfigService.getConfigGoodsesForIndex(
                IndexConfigTypeEnum.INDEX_GOODS_NEW.getType(), 5);
        List<NewBeeMallIndexConfigGoodsVO> recs = indexConfigService.getConfigGoodsesForIndex(
                IndexConfigTypeEnum.INDEX_GOODS_RECOMMOND.getType(), 10);

        Map<Long, Map<String, Object>> dedup = new LinkedHashMap<>();
        List<NewBeeMallIndexConfigGoodsVO> all = new ArrayList<>();
        if (hot != null) all.addAll(hot);
        if (news != null) all.addAll(news);
        if (recs != null) all.addAll(recs);

        for (NewBeeMallIndexConfigGoodsVO vo : all) {
            if (!dedup.containsKey(vo.getGoodsId())) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("goodsId", vo.getGoodsId());
                m.put("goodsName", vo.getGoodsName());
                m.put("goodsIntro", vo.getGoodsIntro());
                m.put("goodsCoverImg", vo.getGoodsCoverImg());
                m.put("sellingPrice", vo.getSellingPrice());
                m.put("tag", vo.getTag());
                m.put("detailUrl", "/goods/detail/" + vo.getGoodsId());
                dedup.put(vo.getGoodsId(), m);
            }
        }
        Map<String, Object> resp = new LinkedHashMap<>();
        resp.put("count", dedup.size());
        resp.put("items", new ArrayList<>(dedup.values()));
        return resp;
    }

    /**
     * 查询指定用户的历史订单列表
     */
    @GetMapping("/orders/user/{userId}")
    public Map<String, Object> getUserOrders(@PathVariable("userId") Long userId) {
        Map<String, Object> params = new HashMap<>();
        params.put("userId", userId);
        params.put("page", 1);
        params.put("limit", 10);
        PageResult pageResult = orderService.getMyOrders(new PageQueryUtil(params));
        Map<String, Object> resp = new LinkedHashMap<>();
        resp.put("userId", userId);
        resp.put("total", pageResult == null ? 0 : pageResult.getTotalCount());
        resp.put("orders", pageResult == null || pageResult.getList() == null ? Collections.emptyList() : pageResult.getList());
        return resp;
    }

    /**
     * 按订单号追踪订单状态与明细
     */
    @GetMapping("/orders/track")
    public Map<String, Object> trackOrder(@RequestParam("orderNo") String orderNo) {
        Map<String, Object> resp = new LinkedHashMap<>();
        NewBeeMallOrder order = orderService.getNewBeeMallOrderByOrderNo(orderNo.trim());
        if (order == null) {
            resp.put("found", false);
            resp.put("message", "未查询到订单号 " + orderNo + " 的记录，请核对订单号是否正确。");
            return resp;
        }
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss");
        resp.put("found", true);
        resp.put("orderNo", order.getOrderNo());
        resp.put("totalPrice", order.getTotalPrice());
        resp.put("orderStatus", order.getOrderStatus());
        resp.put("orderStatusText", NewBeeMallOrderStatusEnum.getNewBeeMallOrderStatusEnumByStatus(order.getOrderStatus()).getName());
        resp.put("payStatus", order.getPayStatus() != null && order.getPayStatus() == 1 ? "已支付" : "未支付");
        resp.put("userAddress", order.getUserAddress());
        resp.put("createTime", order.getCreateTime() != null ? sdf.format(order.getCreateTime()) : "");
        resp.put("updateTime", order.getUpdateTime() != null ? sdf.format(order.getUpdateTime()) : "");
        List<NewBeeMallOrderItemVO> items = orderService.getOrderItems(order.getOrderId());
        resp.put("items", items == null ? Collections.emptyList() : items);
        resp.put("detailUrl", "/orders/" + order.getOrderNo());
        return resp;
    }

    /**
     * 帮已登录用户一键加入购物车
     */
    @PostMapping("/cart/add")
    public Map<String, Object> addToCart(@RequestBody Map<String, Object> body) {
        Map<String, Object> resp = new LinkedHashMap<>();
        Object uidObj = body.get("userId");
        Object gidObj = body.get("goodsId");
        Object cntObj = body.getOrDefault("goodsCount", 1);
        if (uidObj == null || gidObj == null) {
            resp.put("success", false);
            resp.put("message", "请先登录商城账号后再加入购物车");
            return resp;
        }
        NewBeeMallShoppingCartItem item = new NewBeeMallShoppingCartItem();
        item.setUserId(Long.valueOf(uidObj.toString()));
        item.setGoodsId(Long.valueOf(gidObj.toString()));
        item.setGoodsCount(Integer.valueOf(cntObj.toString()));
        String result = shoppingCartService.saveNewBeeMallCartItem(item);
        resp.put("success", "success".equals(result));
        resp.put("message", "success".equals(result) ? "已成功加入购物车！" : result);
        resp.put("cartUrl", "/shop-cart");
        return resp;
    }
}
