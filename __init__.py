import nonebot
from nonebot.plugin import PluginMetadata, require

# =====================================================================
# 【关键修复】从导入列表中删除引发 ImportError 的 ScoreBaseImage
# ==========================================
from .command import *
from .config import Config, maiconfig, driver, ratingdir, coverdir, icondir, music_db_path, mai_sync_data_dir
from .libraries.maimaidx_api_data import maiApi
from .libraries.maimaidx_music import mai, update_daily
from .libraries.lib_music_db import music_db_cache, download_all_covers
from nonebot.log import logger as log

# ==========================================
# 【maimai_sync 数据库整合 — 使用其远程库与本地库，不自行创建】
# ==========================================
from .dependencies import get_user_bind_async, save_user_bind
from .providers import register_provider

# The provider is usable before network-backed song data is ready.  Register
# it during plugin import so dependent plugins can resolve the contract after
# require("Amia-plugin-maimaidx") and receive safe empty results until startup completes.
register_provider()

# 注册并拉取定时计划任务组件。require 只负责触发插件加载，避免覆盖 scheduler 对象。
require('nonebot_plugin_apscheduler')
from nonebot_plugin_apscheduler import scheduler

# =====================================================================
# 【Picmenu-Next 深度适配支持库】
# 声明面向多功能全量大菜单的元数据结构，使其能被图片菜单自动扫描并优雅排版
# =====================================================================
__plugin_meta__ = PluginMetadata(
    name='舞萌DX查分服务',
    description='舞萌 DX 查分插件，成绩来自落雪与水鱼双数据源',
    usage=(
        "【🎵 MaimaiDX 查分专属指令栏】\n"
        "· b50 : 出你的 Best 50 成绩大图\n"
        "· ap50 : 出全 AP 的收曲成就图\n"
        "· minfo <曲目ID> : 查单个谱面的成绩与分数线\n\n"
        "· 水鱼授权状态 : 检查水鱼 OAuth 授权状态\n"
        "· 水鱼筛选 <key=value> : 按条件筛自己的水鱼成绩\n\n"
        "【⚙️ 个人中心与数据源】\n"
        "· mai状态 : 诊断双端绑定与授权状态\n"
        "· 成绩数据：落雪 + 水鱼 双源逐谱面自动汇总\n"
        "· mai曲线 : 【落雪特供】画 Rating 走势折线图"
    ),
    type='application',
    config=Config,
    supported_adapters={'~onebot.v11'},
    extra={
        "author": "Amia-Mizuki-Dev-Team",
        "version": "010",
        "pmn": {"markdown": True},
        # Plan06 变更A/B1：菜单资格闸要求 family/group/order；条目按 command/*.py 实扫全量登记
        "menu_meta": {
            "family": "amia",
            "group": "舞萌DX",
            "order": 10,
        },
        "menu_data": [
            {
                "func": "B50 与 AP50 出图",
                "trigger_method": "指令",
                "trigger_condition": "b50 / B50 / 生成我的B50 / 生成B50 / ap50 / AP50",
                "brief_des": "生成 Best 50 成绩大图与全 AP 成就图",
                "detail_des": "b50 汇总落雪与水鱼双源 Best 50 成绩出图；ap50 生成全 AP 收曲成就图",
                "human": "发「b50」看双源Best50大图，「ap50」出全AP成就图",
                "emoji": "🏆"
            },
            {
                "func": "谱面与分数线查询",
                "trigger_method": "指令",
                "trigger_condition": "minfo / Minfo / MINFO / info / Info / INFO / ginfo / Ginfo / GINFO / 分数线",
                "brief_des": "查询指定曲目谱面的成绩与分数线",
                "detail_des": "minfo/ginfo 按曲目查询谱面成绩与分数线；分数线 直查目标 Rating 所需分数",
                "human": "发「minfo <曲目ID>」查谱面成绩，「分数线」查达标分",
                "emoji": "🔍"
            },
            {
                "func": "个人状态与趋势",
                "trigger_method": "指令",
                "trigger_condition": "mai状态 / 详细信息 / mai个人中心 / 个人状态大盘 / mai曲线 / mai最近 / mai最近成绩 / 最近记录 / 最近成绩 / mai recent / mai热度 / mai热力图 / 热力图 / mai heatmap",
                "brief_des": "查看绑定授权状态、Rating 曲线与最近成绩",
                "detail_des": "mai状态 诊断落雪与水鱼双端绑定与授权；mai曲线 画 Rating 走势折线图；mai最近 查近期成绩；mai热度 出谱面热度热力图",
                "human": "发「mai曲线」看Rating走势，「mai最近」查近期成绩",
                "emoji": "📈"
            },
            {
                "func": "查分插件帮助",
                "trigger_method": "指令",
                "trigger_condition": "mai帮助 / 帮助maimaiDX / 帮助maimaidx",
                "brief_des": "查看舞萌查分指令一览",
                "detail_des": "输出查分插件的全部指令说明与用法示例",
                "human": "发「mai帮助」看查分指令一览与示例",
                "emoji": "📖"
            },
            {
                "func": "曲目检索",
                "trigger_method": "指令",
                "trigger_condition": "查歌 / search / 定数查歌 / search base / bpm查歌 / search bpm / 曲师查歌 / search artist / 谱师查歌 / search charter",
                "brief_des": "按曲名、定数、BPM、曲师、谱师检索曲目",
                "detail_des": "查歌 关键词检索；定数查歌 按定数筛选；bpm查歌 按 BPM 筛选；曲师查歌/谱师查歌 按作者筛选",
                "human": "发「查歌 <关键词>」搜曲名，也能按定数、BPM、曲师筛",
                "emoji": "🎵"
            },
            {
                "func": "定数表与进度查询",
                "trigger_method": "正则",
                "trigger_condition": "定数表 / 完成表 / 进度 / 分数列表 / 我要 / id",
                "brief_des": "按句式查询定数表、完成表、收歌进度与谱面",
                "detail_des": "「13定数表」出定数表；「13AP完成表」「真极舞完成表」出完成表；「13s+进度」出收歌进度；「15.0分数列表」出分数列表；「我要上20分」出涨分方案；「id 123」直查谱面",
                "human": "发「13定数表」「13s+进度」等句式，出表出进度",
                "emoji": "📋"
            },
            {
                "func": "曲目别名查询",
                "trigger_method": "正则",
                "trigger_condition": "有什么别",
                "brief_des": "查询曲目的全部别名",
                "detail_des": "发送「<曲名>有什么别名」或「id <编号> 有什么名称」查询别名库收录的该曲别名",
                "human": "发「<曲名>有什么别名」看这首歌的全部叫法",
                "emoji": "🏷️"
            },
            {
                "func": "水鱼数据源",
                "trigger_method": "指令",
                "trigger_condition": "水鱼筛选 / mai筛选 / df筛选 / 水鱼授权状态 / 水鱼OAuth状态 / df授权状态",
                "brief_des": "按条件筛选水鱼成绩并查看授权状态",
                "detail_des": "水鱼筛选 按 key=value 条件筛自己的水鱼成绩；水鱼授权状态 检查 OAuth 授权情况",
                "human": "发「水鱼筛选 <key=value>」筛成绩，查OAuth授权",
                "emoji": "🌊"
            },
            {
                "func": "名片生成",
                "trigger_method": "指令",
                "trigger_condition": "dxpass / pass / 名片 / 生成名片 / 金卡 / dxpass-confirm / dxpass_confirm / dxpass-cancel / dxpass_cancel",
                "brief_des": "生成舞萌 DX 玩家名片图",
                "detail_des": "dxpass 发起名片生成，按提示确认出图；dxpass-confirm 确认、dxpass-cancel 取消",
                "human": "发「dxpass」按提示确认，生成你的玩家名片图",
                "emoji": "🪪"
            },
            {
                "func": "猜歌游戏",
                "trigger_method": "指令",
                "trigger_condition": "猜歌 / 猜曲绘 / 重置猜歌 / 开启mai猜歌 / 关闭mai猜歌",
                "brief_des": "群内发起听音或看曲绘的猜歌对局",
                "detail_des": "猜歌 听前缀猜曲；猜曲绘 看图猜曲；重置猜歌 重开一局；开启mai猜歌/关闭mai猜歌 控制本群玩法开关",
                "human": "发「猜歌」听音猜曲，「猜曲绘」看图猜曲，群友抢答",
                "emoji": "🎧"
            },
            {
                "func": "别名库管理",
                "trigger_method": "指令",
                "trigger_condition": "更新别名库 / 添加本地别名 / 添加本地别称",
                "brief_des": "更新远端别名库、添加本地别名（管理员）",
                "detail_des": "更新别名库 重新拉取远端别名数据；添加本地别名 在本机曲库追加别名；两者需管理员权限",
                "human": "管理员发「更新别名库」重拉远端别名，补本地词条",
                "emoji": "🛠️"
            }
        ],
    }
)


@driver.on_startup
async def get_music():
    """
    Bot 启动生命周期钩子：
    执行独立的 Token 代理加载，并通过双端串联聚合完成零阻塞数据同步
    """
    # 初始化开放平台 Token 加载
    maiApi.load_token_proxy()
    # 启动诊断：水鱼 OAuth 双通道兑底是否生效（仅回显 client_id 尾 4 位，脱敏）
    log.info(
        f"[maimaidx] DivingFish OAuth configured={maiApi.oauth_configured}, "
        f"client_id=****{maiconfig.diving_fish_oauth_client_id[-4:] if maiconfig.diving_fish_oauth_client_id else 'EMPTY'}"
    )
    log.info(
        "MaimaiDX 数据服务总闸启动就绪。成绩数据已启用 落雪 + 水鱼 双源逐谱面自动汇总模式。"
    )
    
    # 触发双源聚合全量同步（同时向落雪与水鱼拉取歌曲/别名，增量同步曲绘）
    log.info('执行远端全量歌曲大库、跨端特色别名库及本地曲绘自愈补全...')
    await mai.get_music()
    
    # ==========================================
    # 加载 musicDB.json 缓存（落雪官方 song_id 权威列表）
    # 存放在插件目录 Amia-plugin-maimaidx/mai_sync_data/musicDB.json
    # 双源同步时自动生成，每日凌晨 04:00 自动更新
    # ==========================================
    if music_db_path.exists():
        await music_db_cache.load(music_db_path)
        # 清理已损坏的曲绘（大小 < 5KB 或魔数不正确的文件）
        from .libraries.image import is_valid_image, _corrupted_cover_ids, _PLACEHOLDER_SOURCES
        cleaned = 0
        for f in coverdir.glob('*.png'):
            # 占位资源文件是签名黑名单的来源，删掉会让下一进程的黑名单静默为空
            if f.name in _PLACEHOLDER_SOURCES:
                continue
            if f.stat().st_size < 5000:
                _corrupted_cover_ids.add(f.stem)
                f.unlink(missing_ok=True)
                cleaned += 1
            else:
                data = f.read_bytes()[:16]
                if not is_valid_image(data):
                    _corrupted_cover_ids.add(f.stem)
                    f.unlink(missing_ok=True)
                    cleaned += 1
        if cleaned > 0:
            log.info(f'启动时清理 {cleaned} 张损坏曲绘，将在后续步骤重新下载')
        # 基于 musicDB.json 补全缺失的曲绘（marker 只作附带信息，不短路补缺：
        # 曲库新增的键必须逐键校验后补下，否则 B50 会掉占位图）
        if maiconfig.lxnstoken:
            count = await download_all_covers(coverdir, maiconfig.lxnstoken, concurrency=5)
            if count > 0:
                log.info(f'启动时补全曲绘 {count} 张')
    
    # 兼容处理老版本的 JSON 初始化
    if hasattr(mai, 'get_plate_json'):
        try:
            await mai.get_plate_json()
            log.info('同步全版本完工底板牌子 JSON 常量库...')
        except Exception:
            pass
    
    # 初始化群猜歌缓存
    if hasattr(mai, 'guess'):
        mai.guess()
        
    log.success('Maimai DX 本地增量游戏资产自愈自平衡初始化成功！')
    
    # 【关键修复】宽泛捕获预加载逻辑，避免无底座导致开机断流
    if maiconfig.saveinmem:
        try:
            from .libraries.maimaidx_best_50 import ScoreBaseImage
            ScoreBaseImage.load_image()
            log.success('全量核心 Best 50 UI 绘图背景资产成功常驻系统内存')
        except ImportError:
            log.warning('未检测到 ScoreBaseImage 模块，已跳过图片常驻内存步骤（不影响用户正常发指令查分）。')
        except Exception as e:
            log.warning(f'背景资产常驻内存失败，将采用实时读取模式运行: {e}')
    
    # 定数表检查降级提示
    if not list(ratingdir.iterdir()):
        log.warning('检测到定数表文件夹为空！可能导致完成表功能失效，请及时私聊管理员发送「更新定数表」进行生成。')


# 绑定计划任务：每天凌晨 04:00 准时强制触发双路数据源合流强同步，确保两端数据无时差
scheduler.add_job(update_daily, 'cron', hour=4)
