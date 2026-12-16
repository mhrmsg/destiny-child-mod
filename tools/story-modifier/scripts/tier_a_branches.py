# -*- coding: utf-8 -*-
"""Tier A Director Remasters Part 1: 3 Interactive Branch Showcases + Core Main/Frey/Loki Episodes."""
from tier_a_utils import patch_phase, sanitize_weak_mc_staging, apply_branch_split, make_talk


def remaster_233(d):
    """[分支示范 #1] 勒达早安傲娇撒娇重制 (c028_01 + c000_01)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        1: {"dialogue": "Master，今天的早饭人家想吃热腾腾的韩式家常菜嘛。", "pos": "right", "distance": "near", "facial": "sulky"},
        2: {"dialogue": "大清早就这么有精神发号施令啊，我的公主殿下。", "facial": "smile"},
        3: {"dialogue": "哼，我是公主，那负责宠爱照顾公主的当然就只有 Master 您一人了呀。", "facial": "joy"},
        4: {"dialogue": "那不是公主身份，是你唯独在我面前才敢撒的娇吧。", "facial": "smile"},
        5: {"dialogue": "少废话~ 从缔结契约那天起，我就认定要赖定您了。", "facial": "tempt"},
        7: {"dialogue": "总而言之 Master！人家早上想吃亲手做的料理嘛！快点帮我准备填饱肚子的早餐好不好~", "facial": "sulky"},
        8: {"dialogue": "行吧，这可是特选的三分五十九秒浓香咖喱。去加热一下吧。", "facial": "idle"},
        9: {"dialogue": "什么嘛，卡在三分钟和四分钟之间的速食咖喱……\\而且这也不是人家点名的早饭呀！", "facial": "sulky"},
        10: {"dialogue": "想要享受顶级美食，总得先在最心爱的 Master 面前亲自下一次厨才算合格吧？", "facial": "smile"},
        11: {"dialogue": "唔……我还以为当上您的专属公主就能每天躺着被您喂到饱呢……！", "facial": "shy"},
        12: {"dialogue": "嘴上自称孤傲公主的勒达，其实每天早晨都只盼着能和 Master 多待一会儿。", "facial": "idle"},
        13: {"dialogue": "别看她现在一副高高在上的样子，最初还是只靠一点心意就跟了我呢。", "facial": "smile"},
        14: {"dialogue": "呃？！", "facial": "shy"},
        15: {"dialogue": "提起当初契约时被 Master 轻易收服的心动往事，勒达瞬间红了脸。", "facial": "idle"},
        16: {"dialogue": "别、别提当初啦！！好狡猾啊，居然现在还拿来调侃人家！", "facial": "shy"},
        17: {"dialogue": "哪有调侃。能用最简单的一份心意换到独一无二的勒达，对我来说可是稳赚不赔的珍宝。", "facial": "smile", "distance": "near"},
        18: {"dialogue": "……这算什么呀。那份心意，本来就只属于您一个人好不好。", "facial": "shy"},
        19: {"dialogue": "是啊，幸好那时候你没多要别的条件，不然我还得花更多功夫把你哄回来。哈哈哈。", "facial": "smile"},
        20: {"dialogue": "唔……这么一说好像人家很容易被您哄走似的！虽、虽然事实确实只有您办得到……", "facial": "shy"},
        21: {"dialogue": "怎么，不打算吃这份香浓咖喱的话，那我可自己先享用咯？", "facial": "smile"},
        22: {"dialogue": "啊！等、等一下！我吃，人家要吃啦！\\只要是 Master 拿出来的，不管是咖喱还是别的我全都喜欢！", "facial": "shy", "distance": "near"},
        23: {"dialogue": "真乖。那先把你那份端过去热一下？顺便连我的也一起热了。", "facial": "smile"},
        24: {"dialogue": "居然反向使唤堂堂公主殿下……真是坏心眼的 Master！", "facial": "sulky"},
        25: {"dialogue": "谁让你偏偏只对我一个人露这副模样呢？公主角色扮演也该歇会儿啦。", "facial": "smile"},
        28: {"dialogue": "…………帮、帮我热一下嘛。", "facial": "shy"},
        30: {"dialogue": "……微、微波炉的按钮……人家其实不会按啦……\\……Master 帮我热好不好……", "facial": "shy", "distance": "near"},
        32: {"dialogue": "连微波炉都指望着用眼神让 Master 动手……这分明就是想贴近撒娇的借口。", "facial": "idle"},
        33: {"dialogue": "既然想请我帮忙，是不是该拿出一点令我心动的请求才行？", "facial": "smile"},
        34: {"dialogue": "真拿您没办法。只准听这一次哦？\\……听好了。", "facial": "shy"},
        36: {"dialogue": "哼！能得本公主亲自点头赞许，你这坏心眼的 Master 还不快自觉过来宠着我！", "distance": "near", "facial": "sulky"},
        37: {"dialogue": "哪有人一边求抱抱一边用命令口吻说话的啊。", "facial": "smile"},
        38: {"dialogue": "那、那换一句……\\吃了您亲手准备的早饭，人家的心里就全被您填满了吧？", "facial": "shy"},
        40: {"dialogue": "那究竟想让我怎么表达才算过关呀？故意用美食逗人家的坏心眼 Master。", "facial": "sulky"},
        41: {"dialogue": "向重要的人撒娇请求帮忙，怎么能连一句正经好听话都不肯说呢。", "facial": "smile"},
        43: {"dialogue": "来，试着看着我的眼睛，用温柔一点的语气拜托我看看？", "facial": "smile", "distance": "near"},
        44: {"dialogue": "<b>咖喱！帮人家热好啦！大、大笨蛋 Master！</b>", "distance": "face", "facial": "shy", "screen_effect": "dialog_shake"},
        45: {"dialogue": "噗……让你温柔一点，可没让你红着脸扯着嗓子喊啊。", "facial": "smile"},
        46: {"dialogue": "真是爱欺负人的坏主君……人家明明都快把脸贴到桌底下了。", "facial": "shy"},
        47: {"dialogue": "乖，最后再听你老老实实说一遍真心话。不说我可真不动手了哦？", "facial": "smile"},
        48: {"dialogue": "请、请帮人家热一下早餐嘛……我最喜欢的 Master……♡", "facial": "shy", "distance": "face"},
        49: {"dialogue": "嗯——这么老实可爱的勒达，看样子普通微波炉可配不上今天的早餐了。让我想想该怎么宠你？", "facial": "smile", "distance": "near"},
        # Remaining steps 50..57 for phase4 convergence
        50: {"dialogue": "诶诶……可恶的坏主君，连怎么系围裙都这么熟练，人家更移不开视线了啦。", "facial": "shy"},
        51: {"dialogue": "慢慢学就好，反正往后还有一整辈子都在我身边。", "facial": "smile"},
        52: {"dialogue": "昨天还嘴硬说绝不低头的公主，此刻却乖乖跟在 Master 身侧眨巴着眼睛。", "facial": "idle"},
        53: {"dialogue": "等你学会用微波炉又学会做几道小菜，下次我带你去吃全城最棒的大餐。", "facial": "smile"},
        54: {"dialogue": "真的吗？那我可要挑最浪漫、只有我们两个人约会的那种甜点套餐哦，Master！\\还有……下次想亲自给您做一份专属爱心便当！", "facial": "joy", "distance": "near"},
        55: {"dialogue": "明明嘴上说是要报恩，其实满满都是独占的约会预约。", "facial": "idle"},
        56: {"dialogue": "好啦好啦~!现在就手把手教我嘛！\\快来牵着我的手教人家嘛，我最最喜欢的 Master！♡", "facial": "kiss", "distance": "near"},
        57: {"dialogue": "好，先把这碗早饭端好。今天也请多指教啦，我的小公主。", "speaker": "same", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)

    b1_steps = [
        make_talk("唔……Master 突然系上围裙走过来，难道是要……？！", char="c028_01", pos="center", distance="near", facial="shy", bgm="157"),
        make_talk("总不能真让饿着肚子的公主大清早只吃速食咖喱吧。煎两个你最爱的单面溏心蛋。", char="c000_01", pos="left", distance="near", facial="smile"),
        make_talk("唔哇啊……金黄油亮的蛋香飘过来了……\\Master 怎么连下厨都这么温柔又厉害啊！人家彻底没脾气了啦♡", char="c028_01", pos="center", distance="toonear", facial="joy"),
        make_talk("（轻轻踮起脚尖，在 Master 脸颊边飞快啄了一下）……谢谢你，这是只属于我们两个人的秘密早安吻哦♡", char="c028_01", pos="center", distance="face", facial="kiss"),
    ]
    b2_steps = [
        make_talk("呀唔！干、干嘛突然捏人家的脸颊啦，很痒的说——！", char="c028_01", pos="center", distance="face", facial="sulky", bgm="157"),
        make_talk("光看这鼓成小包子的脸颊就可爱得不行。来，我从背后扶着你的手，一起按下启动键？", char="c000_01", pos="left", distance="near", facial="smile"),
        make_talk("笨、笨蛋 Master……胸膛贴这么近，心跳声全被你听见了啦！按钮都要按歪了唔……♡", char="c028_01", pos="center", distance="toonear", facial="shy"),
        make_talk("哼，算你赢啦。作为赔偿……今天的早餐人家要坐到你腿上亲自喂着吃才行！", char="c028_01", pos="center", distance="toonear", facial="tempt"),
    ]
    prompt = make_talk("\u3000", char="none", speaker="none", pos="center")
    apply_branch_split(
        d, 49, prompt,
        "《亲自系上围裙，笑眯眯地替这位小公主煎一份溏心蛋》", b1_steps,
        "《轻轻捏住她鼓起的脸颊，逗她手把手学会用微波炉》", b2_steps,
        branch_bg="bg089_f",
    )


def remaster_39(d):
    """[分支示范 #2] 宿敌御姐弗雷核心对手戏 + 废除车太贤/吴德勋旧CP + 互动分支 (idx=39)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        2: {"dialogue": "在这间工作室一起赶稿倒没问题……不过先说好，这次的主角特辑灵感全要围绕着 Master 来画哦。", "facial": "smile"},
        3: {"dialogue": "呵，那吴德勋今天恐怕得先贡献出她珍藏的十本草稿本当作入场费了。", "facial": "smile"},
        4: {"dialogue": "不是吧？！人家为了记录 Master 的风采熬了好几个通宵呢！", "facial": "shy", "_del": ["before_effect"]},
        5: {"dialogue": "切，你们几个小丫头整天就只会围着那家伙画同人？\\算了……眼光倒是意外地还算勉强及格。", "facial": "sulky"},
        6: {"dialogue": "喂，那边的。比起在这群迷妹里当什么工具人，不如趁早跟本小姐重新缔结只属于强者的契约？", "distance": "near", "facial": "tempt"},
        7: {"dialogue": "别乱挖墙脚啊弗雷，我可是正牌暗影之主。", "facial": "smile", "distance": "near"},
        8: {"dialogue": "哼，契约不契约的……本小姐倒要看看你能让几个人彻底死心塌地跟着你！", "facial": "sulky"},
        9: {"dialogue": "放心吧，只要你需要我的时候，就算再忙我也一定会站在你身前。", "facial": "smile"},
        10: {"dialogue": "好了，时间紧张，直接开干吧！\\除了我们两位搭档外，这回还得再加两个得力帮手。", "facial": "smile"},
        11: {"dialogue": "那边那位气场强得像大姐头的弗雷小姐，还有心思最缜密的蕙兰——来搭把手如何？", "facial": "smile"},
        12: {"dialogue": "让我替你们画手稿？……看在某个笨蛋就在旁边的份上，说说看要做什么吧。", "facial": "serious"},
        14: {"dialogue": "诶诶！！既然要分工组队，泰奥法诺当然要留在这边跟着 Master 一起构图分镜呀~！", "facial": "twinkle", "distance": "near"},
        15: {"dialogue": "嗯嗯！我也想多画几张以 Master 为绝对主角的帅气插画呢，一起坐在 Master 身边吧♡", "facial": "shy"},
        16: {"dialogue": "呜哇！大家别光抢着凑到 Master 旁边呀，我的灵感笔记本都快被你们挤飞啦！", "facial": "joy"},
        17: {"dialogue": "哈哈，嘴上整天念叨着 Master 的英姿，这会儿倒一个个争先恐后抢起了前排位置。", "facial": "smile"},
        18: {"dialogue": "既然德勋人手不够，就让最沉稳可靠的 Master 和我们泰奥法诺联手收尾吧，怎么样？", "facial": "smile"},
        19: {"dialogue": "行，分镜和统筹交给我，你们专心画好每一张名场面就行。", "facial": "serious", "distance": "near"},
        20: {"dialogue": "有 Master 亲自坐在旁边指导，我肯定不会像以前那样容易紧张出错啦。", "facial": "smile"},
        21: {"dialogue": "好~ 那就让我好好发挥，画出只属于 Master 最耀眼的一格！", "facial": "twinkle"},
        28: {"dialogue": "哈哈，放心吧，我们全员的目标都是把 Master 最迷人的一面展现出来嘛。", "facial": "smile"},
        30: {"dialogue": "别自顾自排起名次……算了，本小姐画出来的黑羽之主才是最霸气的。", "facial": "sulky"},
        33: {"dialogue": "四、三点透视？……哼，这点小技法看一遍本小姐就能学会！", "facial": "serious"},
        41: {"dialogue": "突然冒出一堆专业黑话……网点纸又是什么玩意儿？", "facial": "sulky"},
        42: {"dialogue": "喂，Master。坐过来换你替本小姐扶一下尺子，敢看扁我试试看。", "facial": "tempt", "distance": "near"},
        43: {"dialogue": "没问题。不过这页关于暗影之主的台词，怎么被你们偷偷写得这么直白？", "facial": "smile"},
        44: {"dialogue": "这可是同人志的灵魂所在嘛！敢把偏爱堂堂正正画出来才是王道！", "facial": "joy"},
        46: {"dialogue": "哈哈，一聊到创作，你连平时跟在我身后的害羞劲儿都忘得一干二净了。", "facial": "smile"},
        58: {"dialogue": "没错！第三话就是重头戏——《暗影降临，唯独守护在你身侧的誓约》！", "facial": "twinkle"},
        59: {"dialogue": "把大家心中最想对 Master 诉说的心意全塞进了那一页的告白分镜里！", "facial": "shy"},
        60: {"dialogue": "尤其要把主角团为了抢占 Master 身旁位置互不相让的修罗场画得淋漓尽致！！", "facial": "joy"},
        61: {"dialogue": "泰妍还画了超绝特刊《心动☆独占指南！》那个短篇！！哇~! 还有隐藏彩页呢！", "distance": "near", "facial": "twinkle"},
        62: {"dialogue": "你们这帮家伙，画起这种心跳剧情倒是配合得天衣无缝啊。", "facial": "smile"},
        63: {"dialogue": "呀！不小心当着 Master 本尊把隐藏企划全盘托出了……快回去贴网点！", "facial": "shy"},
        64: {"dialogue": "等一下，这一百五十一页往后怎么直接跳到了第一百五十四页？", "facial": "idle"},
        65: {"dialogue": "呀啊！一百五十二和一百五十三页那两张和 Master 牵手的特写忘打包了！", "facial": "shy"},
        66: {"dialogue": "而且上面标注的是与宿敌对决……附加插图怎么全是暧昧壁咚特写啊。", "facial": "smile"},
        67: {"dialogue": "嗯？我翻翻看……怎么画风一转全是黑羽御姐贴着我耳边说话的特写，弗雷你也有出镜？", "facial": "smile"},
        68: {"dialogue": "那两张是我偷偷塞进去的福利彩蛋被发现了啊啊啊~！！", "facial": "shy"},
        73: {"dialogue": "终于……全部……赶……完……了。", "facial": "sigh"},
        74: {"dialogue": "呜……让我靠着休息一会儿……", "facial": "sigh"},
        76: {"dialogue": "少偷懒，连这点通宵都撑不住的话，待会儿去漫展怎么抢前排——嘛，我也稍微眯五分钟。", "facial": "sulky"},
        78: {"dialogue": "什么？！离印刷厂截稿还有十分钟？！都给我打起精神！", "facial": "serious"},
        79: {"dialogue": "呜嗯……再睡五分钟……梦里 Master 还在夸我画得棒呢……呼呼……", "facial": "shy"},
        80: {"dialogue": "谁让你真睡得这么香啊！……算了，看在你也尽力了的份上，叫不醒再让那家伙出马好了。", "facial": "sulky"},
        87: {"dialogue": "姐姐……太阳晒屁股咯，Master 已经坐在门口等你一起去吃早饭啦♡", "facial": "smile", "distance": "near"},
        88: {"dialogue": "哇啊啊啊！！什么？！可不能让 Master 在外面等急了！我现在立刻满血复活！！", "facial": "twinkle", "distance": "near"},
        89: {"dialogue": "……真是够直白有效的一招。", "facial": "sulky"},
        91: {"dialogue": "看，一句话精准命中所有少女的死穴。", "facial": "smile"},
        93: {"dialogue": "泰妍、蕙兰！全搞定啦！我们四格番外也顺利画完发过去了！", "facial": "joy"},
        97: {"dialogue": "刚打包传上云端服务器了，你们那份赶快和 Master 的终审稿一起提交印刷吧。", "facial": "serious"},
        106: {"dialogue": "唔……熬夜果然好拼，今晚一定要请 Master 和大家吃顿大餐才算交代！", "facial": "smile"},
        107: {"dialogue": "倒也不用那么急着表现，先照顾好自己的黑眼圈吧。", "facial": "sulky"},
        108: {"dialogue": "每回做完一本给 Master 看的企划，大家都会莫名充满干劲呢。", "facial": "smile"},
        109: {"dialogue": "切……一群陷入热恋似的傻丫头……", "facial": "sulky"},
        110: {"dialogue": "嗯，通宵守着你们校对完，总算能喘口气了。", "facial": "smile"},
        111: {"dialogue": "哼，昨晚靠在桌边打盹的时候倒是一点防备都没有……真想发给全魔界看？……喂，我拍了照片要看么？", "distance": "face", "facial": "tempt"},
        112: {"dialogue": "敢拿出来我可就不客气了——说起来，弗雷你自己昨晚偷偷画的彩页，是不是还没让我过目呢？", "facial": "smile", "distance": "near"},
        # Phase 4 tail (steps 113..122)
        113: {"dialogue": "咳、说回正事，契约者们，我有个疑问。", "facial": "serious"},
        114: {"dialogue": "怎么了怀亚特？随时问吧。", "facial": "smile"},
        115: {"dialogue": "我们的展位是最靠角落那片没错吧？", "facial": "serious"},
        116: {"dialogue": "确定……不对，最显眼的中央特展区怎么也写着我们的社团名？！", "facial": "surprise"},
        117: {"dialogue": "哇……难不成是谁暗中把VIP黄金展位直接给我们包下来了？！", "facial": "twinkle"},
        118: {"dialogue": "整排展架上摆得整整齐齐的全是 Master 主角特刊！", "facial": "joy"},
        119: {"dialogue": "而且现场排起的长龙全都是来抢特刊签名的妹妹们，热度简直炸裂了啊！！", "facial": "twinkle"},
        120: {"dialogue": "哎呀，大老板们总算来了，VIP 包场物资已全部就位，请各位检阅吧~！", "facial": "smile"},
        121: {"dialogue": "这批豪华同人特典全是以吴德勋小姐和暗影之主阁下的名义统一下单的，您看满意吗？", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)

    b1_steps = [
        make_talk("（趁她举起手机炫耀的瞬间顺势扣住手腕，顺手拉近两人的距离，凑到她耳畔低声轻笑）……让我看看，偷拍我的照片里，到底是谁一直红着脸在旁边盯着我看？", char="c000_01", pos="left", distance="near", facial="smile", bgm="157"),
        make_talk("唔哇——？！你这家伙怎么突然靠这么近！快、快放手！", char="c051_02", pos="center", distance="toonear", facial="shy", screen_effect="dialog_shake"),
        make_talk("怎么，刚才不是很嚣张地说抓到了我打盹的把柄么？既然藏不住了，干脆老老实实承认：其实本小姐也很期待在展会上独享我的时间，对不对？", char="c000_01", pos="left", distance="near", facial="smile"),
        make_talk("……啰、啰嗦！！就算本小姐真是这么想的，那也得由我先挑最靠前排的位置才算数！敢分给别人超过一半的视线，本小姐绝不饶你……笨蛋 Master！♡", char="c051_02", pos="center", distance="face", facial="tempt"),
    ]
    b2_steps = [
        make_talk("（从容抱臂轻笑，抬手敲了敲桌面）那张照片姑且让你留着作纪念。作为交换，今天展会所有的特刊发行与VIP庆功席位，我全数替你们承包下来了。", char="c000_01", pos="left", distance="near", facial="smile", bgm="157"),
        make_talk("哇啊啊啊！Master 万岁！！果然唯独 Master 才是最懂我们少女心的完美君主呀！！♡", char="c482_00", pos="right", distance="near", facial="twinkle"),
        make_talk("谢谢您一直这么纵容大家……今晚大家一起为 Master 好好庆祝一番吧♡", char="c482_01", pos="center", distance="near", facial="smile"),
        make_talk("切……真会收买人心啊你这家伙。不过——既然包场了，最中间那个离你最近的位子，可必须提前替本小姐留好哦！", char="c051_02", pos="center", distance="face", facial="sulky"),
    ]
    prompt = make_talk("\u3000", char="none", speaker="none", pos="center")
    apply_branch_split(
        d, 112, prompt,
        "《扣住弗雷的手腕拉近距离，低声反逗这位嘴硬的黑羽御姐》", b1_steps,
        "《从容抱臂轻笑，直接宣布替大家包下展台黄金区当作专属庆功宴》", b2_steps,
        branch_bg="bg409_f",
    )


def remaster_1020(d):
    """[分支示范 #3] 练习向麦伊斯特鲁告白 -> 向 Master 练习告白 + 撞见互动分支 (idx=1020)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        2: {"dialogue": "上次卢萨卡为 Master 唱响的那首心意情歌实在太打动人了……\\我也绝不能一直退在幕后啊……", "facial": "serious"},
        3: {"dialogue": "至少这次……我也想亲口把这份真心传达给他。", "facial": "shy"},
        4: {"dialogue": "塞顿？今天明明是难得的休息日，你怎么独自关在排练室里练声？", "facial": "smile"},
        5: {"dialogue": "呀啊？！大、大师前辈？！你什么时候进来的！", "facial": "shy", "_del": ["before_effect"]},
        6: {"dialogue": "哈哈，看你脸红成这个样子，难不成是在排练只打算唱给哪位大人物听的私人告白曲？", "facial": "smile", "distance": "near"},
        7: {"dialogue": "既然是为了心上人努力，可别把嗓子提前练哑了呀。", "facial": "smile"},
        8: {"dialogue": "呜、不是啦！才不是什么私人表白——只是新舞台的歌词反复顺几遍而已！", "facial": "shy", "distance": "near"},
        9: {"dialogue": "<color=808080>(绝不能被前辈看穿……人家是在偷偷练习向 Master 告白的台词啊……)</color>", "facial": "shy"},
        10: {"dialogue": "呵呵，放心好了，我什么都没猜到~ 总之面对重要之人时，坦率微笑就是最好的武器。去加油吧。", "facial": "smile"},
        11: {"dialogue": "嗯、谢谢前辈……大师今天特意过来一趟，是有舞台安排找我吗？", "facial": "idle"},
        12: {"dialogue": "本来只是顺路来拿份曲谱，刚好听见屋里有动静，想顺便提醒你今晚 Master 似乎有空来视察排练进度。", "facial": "smile"},
        13: {"dialogue": "虽然不是非要今天上台，但你若准备好把心意唱给他听，今晚可是绝佳的机会哦。", "facial": "tempt"},
        14: {"dialogue": "真、真的吗？！Master 今晚会过来……？！", "facial": "twinkle", "distance": "near"},
        15: {"dialogue": "祝你好运啦，可爱的小后辈~ 先走一步咯。", "facial": "smile"},
        17: {"dialogue": "呼……差点就被大师前辈全猜中了……\\不过晚上 Master 真的要来听排练啊！", "facial": "shy", "distance": "near"},
        18: {"dialogue": "好、稳住心情……一定要在 Master 亲自到来之前，把最动人的告白练顺畅！", "facial": "serious"},
        21: {"dialogue": "首先……那个……\\『M、Master，其实我早就喜欢上您了！』", "facial": "shy", "distance": "near"},
        22: {"dialogue": "是不是稍微直白了一点……？\\那么换成『我好仰慕您，最爱 Master 了！』", "facial": "shy"},
        24: {"dialogue": "『……哪怕只能以最微小的光陪伴在身旁，我也想永远留在 Master 身边……』", "facial": "shy", "distance": "face"},
        25: {"dialogue": "唔，再温柔诚挚一点……眼神要直直望进 Master 眼里才行对吧？再来一次！", "facial": "serious", "pos": "center"},
        26: {"dialogue": "哇啊……（屏住呼吸悄悄鼓掌）", "facial": "twinkle"},
        27: {"dialogue": "卢、卢萨卡？！你怎么在这里！", "facial": "shy", "distance": "near"},
        28: {"dialogue": "呵呵~ 刚刚那句告白台词，甜得人家心都要化掉咯♡", "facial": "smile", "distance": "near"},
        29: {"dialogue": "玛斯？！连你也在门外偷听？究竟听见了多少啊——！！", "facial": "shy"},
        30: {"dialogue": "听到大师前辈说今晚有大人物视察，我们当然得来替塞顿加油撑场呀~", "facial": "smile"},
        31: {"dialogue": "原以为是在排练合唱……没想到一推门就听见这么火热的真情告白，我都替你心跳加快了呢♡", "facial": "shy"},
        32: {"dialogue": "所以~ 这个绝密特训就是准备送给 Master 的对吧♡", "facial": "tempt"},
        34: {"dialogue": "呼……既然都被你们发现啦……\\没错。就像之前卢萨卡借着歌声向 Master 传达心意一样，我也想亲口告诉他。", "facial": "shy"},
        35: {"dialogue": "原来是向 Master 表白呀！这绝对是最棒的决定——只要是真诚的心意，Master 一定会被打动的！", "facial": "twinkle", "distance": "near"},
        36: {"dialogue": "难得下这么大决心！好吧~ 要不要先拿我们试演一遍，让我们把关一下打多少分？", "facial": "joy"},
        37: {"dialogue": "拿、拿你们当成 Master 来演吗……？", "facial": "shy"},
        38: {"dialogue": "嘿嘿，把心跳调整到最高档，闭上眼想象最喜欢的 Master 就站在门前……来吧！", "facial": "smile"},
        39: {"dialogue": "（吱呀——）正在这时，练习室的木门悄无声息地被人从外面轻轻推开了。", "char": "c000_01", "speaker": "same", "pos": "left", "distance": "near", "facial": "smile", "before_effect": "enter_from_left_slow"},
    })

    b1_steps = [
        make_talk("（轻轻鼓起掌走向排练台，微笑着望进塞顿发红的双眸）不用拿她们当替身了。刚刚那句『想永远留在身边』的练习，我全数一字不落地听见咯，塞顿。", char="c000_01", pos="left", distance="near", facial="smile", bgm="157"),
        make_talk("咦——？！M、Master……您从什么时候开始站在门外的……呜呜，脸烫得快冒烟了……！！", char="c349_00", pos="center", distance="toonear", facial="shy", screen_effect="dialog_shake"),
        make_talk("（抬手替她顺好垂落肩头的发丝）不用躲也不用慌，你的心意我全部收下了。往后不管是舞台上还是私底下，我的视线都会好好停在你身上的。", char="c000_01", pos="left", distance="near", facial="smile"),
        make_talk("太好了……原来我的祈祷真的传达到了……♡ 从今以后，塞顿的每一首歌、每一分心跳，都只唱给 Master 一个人听！", char="c349_00", pos="center", distance="face", facial="twinkle"),
    ]
    b2_steps = [
        make_talk("（放轻脚步悄然走到正闭眼紧张深呼吸的塞顿身前，低笑一声伸出手替她托住微微发颤的指尖）既然要模拟男主角，不如直接由本尊来当你的搭档如何？", char="c000_01", pos="left", distance="near", facial="smile", bgm="157"),
        make_talk("呀……这只手的温度——？！（猛地睁大眼睛撞入 Master 温柔笑颜里）Ma、Master……？！", char="c349_00", pos="center", distance="face", facial="shy", screen_effect="dialog_shake"),
        make_talk("台词还没念完可不许中途卡壳。来，照着心里最想说的那句话，再小声向我念一次？", char="c000_01", pos="left", distance="near", facial="smile"),
        make_talk("……嗯。Master，我喜欢你——比世上所有的星光与掌声加起来，都要更加喜欢您♡", char="c349_00", pos="center", distance="toonear", facial="kiss"),
    ]
    converge = [
        make_talk("哇哦~ 大圆满成功！塞顿这一波直球告白简直满分中的满分嘛♡", char="c348_00", pos="right", distance="near", facial="joy", background="bg123_f"),
        make_talk("太棒了……祝贺你，塞顿！不过接下来轮到我的时候，Master 可也要一样认真偏心倾听才行哦♡", char="c450_02", pos="right", distance="near", facial="shy"),
    ]
    prompt = make_talk("\u3000", char="none", speaker="none", pos="center")
    apply_branch_split(
        d, 39, prompt,
        "《悄悄鼓掌走进排练室，温柔接下她的告白：‘我全听见咯，塞顿。’》", b1_steps,
        "《悄然走上前牵起她的手亲自当男主角，低声引导她说出最后一句心意》", b2_steps,
        converge_prepend=converge, branch_bg="bg123_f",
    )


def remaster_18(d):
    """[主线核心] 便利店暗影据点重制: 去打工受气 -> 暗影君王隐居据点 + 护短夏尔 (idx=18)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        1: {"dialogue": "主公！", "facial": "serious"},
        2: {"dialogue": "嘘，夏尔，小声点。我正在清点这条街区的异常能量流向呢。", "facial": "smile", "distance": "normal", "screen_effect": "none"},
        3: {"dialogue": "小鬼店员，那排货架后面有点异常，你过去看一眼。", "facial": "idle"},
        4: {"dialogue": "放心吧店长，这点小事交给我处理就行。", "facial": "idle", "before_effect": "none"},
        5: {"dialogue": "顺手把那箱饮料搬上货架，手脚麻利点~", "facial": "idle"},
        6: {"dialogue": "行，顺手搞定。", "facial": "smile"},
        7: {"dialogue": "哼，《在这个街区讨生活可不能光坐着晒太阳!》", "facial": "idle"},
        8: {"dialogue": "说的没错。刚好我也借这间店铺当个清净的观测据点。", "facial": "idle"},
        9: {"dialogue": "去吧，货物放那边就行。", "facial": "idle"},
        10: {"dialogue": "OK。……看店长完全感知不到夏尔的存在，反倒省了我不少口舌解释。", "facial": "smile"},
        11: {"dialogue": "主公！！", "facial": "serious"},
        12: {"dialogue": "怎么突然这么激动，夏尔？发生什么事了？", "facial": "idle", "screen_effect": "none"},
        13: {"dialogue": "呜……属下实在看不过去了！", "facial": "sad"},
        14: {"dialogue": "嗯？怎么突然还红了眼眶？", "facial": "smile"},
        15: {"dialogue": "主公明明尊贵无双，怎能让区区凡人店长在这里对您颐指气使！", "facial": "angry"},
        16: {"dialogue": "嗯？原来是在替我鸣不平啊。", "facial": "smile"},
        17: {"dialogue": "怎么能让伟大的暗影之主在这种狭小店铺里委屈自己、亲自搬货……！", "facial": "serious", "distance": "near"},
        18: {"dialogue": "放心好了，这点重量连热身都算不上。", "facial": "smile"},
        19: {"dialogue": "不行！这等俗事岂能让主公受累！", "facial": "angry"},
        20: {"dialogue": "好啦，收起架势，别把人界货架劈开了。", "facial": "smile"},
        21: {"dialogue": "请立刻随我回公馆吧，主公！", "facial": "serious"},
        22: {"dialogue": "哪儿来的那么夸张啊，听我解释两句好不好？", "facial": "smile"},
        23: {"dialogue": "哈哈哈~ 看来我们忠心又护短的小夏尔，完全不懂 Master 的低调恶趣味呢~是吧♡", "facial": "smile"},
        24: {"dialogue": "既然隐居人界，究竟为何还要在这儿屈尊值守呢？", "facial": "idle"},
        25: {"dialogue": "隐藏行踪、顺便免费蹭空调与现世零食补给，多省心的一步妙棋。", "facial": "smile"},
        26: {"dialogue": "恕难从命！", "facial": "serious"},
        27: {"dialogue": "噢？这么坚决？", "facial": "smile", "before_effect": "none", "screen_effect": "none"},
        28: {"dialogue": "英明神武的主公若天天被凡夫俗子支使，夏尔的心简直要碎成一片片了……", "facial": "sad"},
        29: {"dialogue": "傻丫头，观察现世百态本就是统御魔界前最实用的功课——更何况还能把莫娜那份甜品捎回去呢。", "facial": "smile"},
        30: {"dialogue": "若果真必不可免，那这份辛劳便全部交给夏尔一人承担吧！", "facial": "serious"},
        31: {"dialogue": "你倒是比谁都护着我啊。", "facial": "smile", "distance": "near", "screen_effect": "none"},
        32: {"dialogue": "我夏尔在此立誓！主公的每一分负重与繁琐，哪怕是再微小的工作我也愿为您全权代劳！", "facial": "serious"},
        33: {"dialogue": "别跟这间便利店如临大敌似的，只是在现世做个掩护据点而已。", "facial": "smile"},
        34: {"dialogue": "居然被称为……《便利店》？！", "facial": "surprise"},
        35: {"dialogue": "对呀，怎么了？", "facial": "idle", "before_effect": "none"},
        36: {"dialogue": "这难道是什么……暗藏玄机的酷刑机关或练兵营地吗？！", "facial": "serious"},
        37: {"dialogue": "酷刑机关……？你脑洞里到底装了些什么奇奇怪怪的东西啊。", "facial": "smile", "before_effect": "none", "screen_effect": "none"},
        38: {"dialogue": "那请问……《便利店》究竟是何种神秘宝库？", "facial": "idle"},
        39: {"dialogue": "顾名思义，就是备齐了日常补给、专门给这一带路人提供便利的小店呀。", "facial": "smile"},
        40: {"dialogue": "专供……《便利》的秘境商铺？", "facial": "idle"},
        41: {"dialogue": "对，你想吃什么零食这儿基本都有。", "facial": "smile"},
        42: {"dialogue": "原来这间看似平凡的小店，竟是主公为积蓄暗影军资而设的伪装补给站……！", "facial": "twinkle"},
        43: {"dialogue": "你要这么浪漫化理解倒也行。看这满满一墙存货，气派吧？", "facial": "smile"},
        44: {"dialogue": "确实！这般丰富的干粮与晶莹冰饮瞬间便列阵而出！", "facial": "twinkle"},
        45: {"dialogue": "哼哼，很适合用来囤积零食吧？", "facial": "smile"},
        46: {"dialogue": "有如此海量战略补给坐镇，足以支撑主公从容应对魔界诸敌的持久消耗战！", "facial": "serious"},
        47: {"dialogue": "还真给你脑补成战备指挥中心了……行吧，随你开心。", "facial": "smile", "before_effect": "none"},
        48: {"dialogue": "连洁具饮水皆如此齐备，想必主公早已在此密谋宏图大业多时……", "facial": "serious"},
        49: {"dialogue": "被你这么一吹，搞得我也认真想把整条街的便利店都收入囊中当永久据点呢。", "facial": "smile", "before_effect": "none"},
        50: {"dialogue": "果然……！不愧是我毕生追随的暗影君王！", "facial": "twinkle"},
        51: {"dialogue": "我懂了！主公忍辱潜伏实则是在稳扎稳打积攒军资！从今天起我夏尔也留在这儿日夜护卫主公左右！", "facial": "joy"},
        52: {"dialogue": "只要你别再吓着过来买关东煮的客人，随时欢迎在我身边晃悠。", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_177(d):
    """[开篇同居] 与媚魔莫娜轻松温馨同居启程 (idx=177)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        2: {"dialogue": "与诱惑媚魔莫娜在人界展开的共同生活。"},
        3: {"dialogue": "别人或许羡慕不来，可这位动不动就贴近撒娇的小恶魔助手，有时还真是黏人到让人没辙。"},
        4: {"dialogue": "偏偏只要涉及争夺战的每一步棋，她又比谁都要护主靠谱。"},
        5: {"dialogue": "呼……今天的阳光倒是格外暖和啊。", "facial": "smile", "pos": "left"},
        6: {"dialogue": "哎呀~ Master 今天心情看起来相当从容嘛！我还以为你会怕热喊累呢♡", "facial": "smile", "distance": "near"},
        7: {"dialogue": "这点重量算得了什么——倒是莫娜你再往我背上靠过来，小心重心真全压进怀里了。", "facial": "smile"},
        8: {"dialogue": "嘻嘻~这叫随时随地紧贴最喜欢的 Master 嘛♡", "facial": "tempt"},
        9: {"dialogue": "话虽这么说，她靠过来时的份量与心跳确实一点都不含糊。"},
        10: {"dialogue": "就这样一边回应着莫娜毫无掩饰的亲昵玩笑、并肩漫步前行，不知不觉间……"},
        13: {"dialogue": "前方似乎出现了一处被异常魔力笼罩的未知角落。"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_1563(d):
    """[莫娜日常] 去打工羞辱，掌控局势的莫娜贴心互动 (idx=1563)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        1: {"dialogue": "周边暂时没有异动，这片区比想象中平静得多。", "facial": "idle"},
        2: {"dialogue": "《这么平静？》\\嘿嘿~ Master 每次侦查完都要故意故作轻松的样子，真是越看越迷人呢♡", "facial": "tempt"},
        3: {"dialogue": "别悄无声息就贴到耳边吹气啊，小狐狸。", "facial": "smile", "screen_effect": "none"},
        4: {"dialogue": "我可是故意等你的！\\就知道你肯定偷偷跑去那家店喝咖啡顺带暗中盯梢吧？", "facial": "smile"},
        5: {"dialogue": "难不成是担心本小姐突然从背后扑进怀里吓一跳嘛~？♡", "facial": "tempt"},
        6: {"dialogue": "你这股香风老远我就察觉到了，哪会被吓到。不过——扑进怀里我倒是欢迎。", "facial": "smile", "distance": "near", "screen_effect": "none"},
        7: {"dialogue": "嘴上占这么大便宜，莫娜可也要害羞起来咯~", "facial": "smile"},
        8: {"dialogue": "好啦，说正事吧，今天跟踪调查有什么好东西~？", "facial": "pretense"},
        9: {"dialogue": "哪有什么惊天秘密~ 我只是顺路出来透口气，把巴托里那边的动静摸清楚而已。", "facial": "smile"},
        10: {"dialogue": "哎呦，真的只是顺路~？", "facial": "tempt"},
        11: {"dialogue": "连出门的路线都挑得这么恰巧，我还以为某位暗影之主又被哪位美人勾走魂了呢♡", "facial": "sulky"},
        14: {"dialogue": "……所以说，亲自摸透了巴托里与契约者的全部底牌，就准备回我身边报到了吗？", "facial": "smile"},
        15: {"dialogue": "真是的，整天让人心痒痒的，明明知道我最在意您的安全嘛。", "facial": "shy"},
        16: {"dialogue": "哪怕只是为了让我少操半分心，往后出门可都要带上我哦~？♡", "facial": "tempt", "distance": "near"},
        17: {"dialogue": "听上去可不像是在抱怨，倒像某位首席助理在吃醋查岗啊。", "facial": "smile"},
        18: {"dialogue": "查岗什么的……真是伤心~ 那分明是莫娜对 Master 独一份的偏爱嘛~♡", "facial": "shy", "screen_effect": "none"},
        19: {"dialogue": "守护在您左右本来就是助手最幸福的特权吧？\\放心，莫娜永远只站在您这边。", "facial": "smile", "distance": "near"},
        20: {"dialogue": "看着您表面从容不迫、暗中把全局握在掌心的模样，莫娜真是越看越着迷……", "facial": "tempt"},
        21: {"dialogue": "不过外头风冷，今天侦查到这里就好，我们一起回家吧？", "facial": "smile"},
        22: {"dialogue": "至于家里那位鬼灵精达菲……搞不好正憋着什么黏人大招等您回去哄她呢♡", "facial": "joy"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_3201(d):
    """[助手日常] 莫娜丽莎拌嘴互动 (idx=3201)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        3: {"dialogue": "最喜欢的 Master~♡\\那个小学生模样的新天子，您看怎么安顿好呀？", "facial": "tempt"},
        4: {"dialogue": "按规矩好好照料就行，我心里自有分寸。", "facial": "smile"},
        5: {"dialogue": "天子与契约者固然各有性格，不过我相信有 Master 坐镇，大家很快都会步入正轨。", "facial": "idle"},
        6: {"dialogue": "没错，一个个循序渐进收服就好了。", "facial": "smile", "before_effect": "none"},
        7: {"dialogue": "哎，丽莎嘴上这么说，背地里还不是同样寸步不离盯着我们 Master♡", "facial": "tempt"},
        8: {"dialogue": "天子们再怎么调皮，最后还不是全都被 Master 的温柔和器量拴得死死的嘛♡", "facial": "smile"},
        9: {"dialogue": "行了行了，你们两个整天一唱一和，快出发干正事去吧。", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_1148(d):
    """[开篇教学] 去掉“小鬼恶魔”，树立暗影君王威仪 + 莫娜娇俏指导 (idx=1148)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        2: {"dialogue": "让我仔细看看这份关于 <color=ff9900>魔王争夺战</color> 的规则手册。", "facial": "serious"},
        3: {"dialogue": "真认真呢~♡\\那我就考考亲爱的 Master，您知道 <color=ff9900>契约者</color> 和 <color=ff9900>天子</color> 是什么关系吗？", "facial": "smile"},
        4: {"dialogue": "让人类契约者的灵魂与魔力交融……从而诞生的专属战力吗？", "facial": "idle"},
        5: {"dialogue": "哇哈~♡ 一点就透呢！不愧是暗影君王，比想象中敏锐得多嘛~♡", "facial": "joy"},
        8: {"dialogue": "也就是说……只要收集越多的灵魂与信赖，就越能打造出无敌阵容对吧。", "facial": "smile"},
        12: {"dialogue": "那莫娜老师，要是有人敢半路偷懒弃权会怎么样？", "facial": "smile"},
        13: {"dialogue": "这可是登顶魔王宝座的大事，Master 可绝对不许开溜哦~♡", "facial": "tempt"},
        14: {"dialogue": "现在就跟紧我，先去把温柔可人的德米泰勒收进麾下吧♡", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_2414(d):
    """[主线核心] 宿敌弗雷初露锋芒 + Master 从容接招不慌 (idx=2414)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        4: {"dialogue": "哎呀？现在这报道越来越有意思了，连魔界都不敢抬头看本小姐的小喽啰们也敢出来抢风头？", "facial": "sulky"},
        6: {"dialogue": "……被追上是您自己把精力拿去挑衅对手的结果。\\……弗雷大小姐可从来没让我省过心……", "facial": "idle"},
        10: {"dialogue": "切，跟紧本小姐走就是！早晚让整个魔界记住我的名字。", "facial": "serious"},
        21: {"dialogue": "哈，所谓《安全争夺》，听上去倒更像是给暗潮涌动的狩猎提前敲响开场锣啊。", "facial": "smile", "before_effect": "none"},
        22: {"dialogue": "不过想拿我当靶子，怕是那些冒失的候补生还不够格。", "facial": "serious"},
        24: {"dialogue": "嗯？丽莎这么盯着我看，是有自己的见解了？", "facial": "idle", "screen_effect": "none"},
        26: {"dialogue": "别光摇头笑呀，让我听听我们首席大管家的犀利高见？", "facial": "smile"},
        28: {"dialogue": "放心吧，只要话在理，我随时乐意倾听——毕竟我可不是听不进良言的昏君。", "facial": "smile"},
        29: {"dialogue": "《既然如此……Master 如今像晨间大爷一样悠哉靠在沙发上看电视的模样，实在和野心勃勃的魔王相去甚远呢。》", "facial": "pretense"},
        30: {"dialogue": "好家伙，一开口就拿闲适日常开刀啊。", "facial": "smile", "screen_effect": "none"},
        32: {"dialogue": "停、再毒舌下去我今晚可不让某人碰红茶咯。", "facial": "smile", "screen_effect": "none"},
        34: {"dialogue": "好啦，话我听进去了，可别真没完没了吐槽个够。", "facial": "smile"},
        35: {"dialogue": "话虽如此，丽莎每次看似毒舌的督促，其实全是因为把我的前程看得比任何人都重。", "facial": "idle"},
        37: {"dialogue": "受教了受教了~ 那丽莎大管家接下来打算怎么安排特训？", "facial": "smile"},
        38: {"dialogue": "能这么干脆接纳逆耳忠言……确实像样。", "facial": "smile"},
        39: {"dialogue": "不过，若真想稳坐魔王宝座，接下来的每一场契约都绝不能掉以轻心。", "facial": "serious"},
        40: {"dialogue": "明白。说起来，你换好大衣是准备出门物色新契约者了？", "facial": "idle"},
        42: {"dialogue": "听说《大规模候选人狩猎》马上要启动了，出去时候留意点动静。", "facial": "serious"},
        43: {"dialogue": "我会在家里把据点稳住，顺便准备几套反制对策。", "facial": "idle"},
        47: {"dialogue": "莫娜，顺手搭把手看着点这位急性子的大管家别挑最硬的骨头独自硬刚。", "facial": "smile", "before_effect": "none"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_2492(d):
    """[主线三方] 弗雷与伊芙试探交锋 + Master 稳步压场 (idx=2492)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        1: {"dialogue": "招惹敌人的本事倒是一点没减啊，芙蕾雅？\\没想到会独自跑到这种地方来。", "facial": "smile"},
        2: {"dialogue": "嘿嘿，手脚可真够快的嘛伊芙！\\你身后那位，想必也不是走走过场而已吧！", "facial": "tempt"},
        3: {"dialogue": "你家的暗影之主又藏哪儿看戏去了？", "facial": "sulky"},
        6: {"dialogue": "不管是我还是下面那位，再不亮出底牌可就晚咯。", "facial": "serious"},
        7: {"dialogue": "看那下方，认识那位不速之客吗？", "facial": "serious"},
        12: {"dialogue": "看样子也是个借着掠夺天子到处树敌的家伙，真够张扬。", "facial": "serious"},
        15: {"dialogue": "别提了，上次硬碰硬刚交手就差点翻船，连大将风范都差点丢光。", "facial": "sulky"},
        20: {"dialogue": "又不是开百货市场，一次性驱使这么多天子究竟想干什么？", "facial": "serious"},
        21: {"dialogue": "十有八九是个半吊子暴发户。趁那家伙还没反应过来，咱俩要不要先抢先手？", "facial": "tempt"},
        23: {"dialogue": "本小姐独自动手绰绰有余，用不着和傲慢的家伙联手。", "facial": "serious"},
        24: {"dialogue": "哼，听见了吧，暗影之主？藏在暗处也差不多该出来给我撑个场面了吧？", "distance": "near", "facial": "sulky"},
        25: {"dialogue": "行了，本就没有隐藏一辈子的打算。有我在，用不着两位大小姐替我操心。", "distance": "near", "facial": "serious"},
        26: {"dialogue": "况且从刚才起就看穿全部陷阱的人，可不止你一个啊，弗雷。", "facial": "smile"},
        27: {"dialogue": "嘴硬什么呀……不过你此刻站在这里，还不是顺着本小姐的节奏走？", "facial": "tempt"},
        29: {"dialogue": "既然现在咱俩站在同一条线上，互相照应才是最聪明的赢法吧。", "facial": "sulky"},
        30: {"dialogue": "怎么说？按原定作战拿下前面那伙人，还是趁现在由我带头冲？", "facial": "smile"},
        31: {"dialogue": "要按你的性子早冲下去了吧？偏偏还在等我开口——还真是口是心非啊。", "facial": "smile", "before_effect": "none"},
        32: {"dialogue": "谁、谁等你们了！！本小姐只是懒得吃亏而已！", "facial": "shy", "distance": "near"},
        33: {"dialogue": "懂，黑羽大小姐的面子最要紧。只是底下明显是个蓄谋已久的饵。", "facial": "smile"},
        34: {"dialogue": "对方故意把阵仗摆得这么嚣张……多半另有所图。", "facial": "serious"},
        35: {"dialogue": "正因对方巴不得别人不敢踩进陷阱，我们才更要正大光明地把局掀翻给他们看，笨蛋 Master！", "facial": "joy", "before_effect": "none"},
        37: {"dialogue": "趁对手底气还没养全，直接正面粉碎才痛快——有你在背后掠阵，难不成还会怕？", "facial": "tempt", "distance": "near"},
        38: {"dialogue": "……既然都说到这份上了，那就由我替你们开路吧。", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_2408(d):
    """[雪山温泉大作战] 清理 c110 弗林斯前夫/男性残留 + 提升千叶对 Master 好感 (idx=2408)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        14: {"dialogue": "这位气势逼人的冰山大姐又是哪位？", "facial": "idle"},
        22: {"dialogue": "哪怕她不在身边，也丝毫不成问题。\\况且这位沉稳可靠的 Master 一直在帮我照顾大家。", "facial": "smile"},
        23: {"dialogue": "哦？就是这位看似随和其实深不可测的年轻人？", "facial": "serious"},
        24: {"dialogue": "丽莎说得对，可不能白白卷进误会里……抱歉打断，其实我有几句话想解释清楚。", "facial": "idle"},
        31: {"dialogue": "一出来就用这么冲的口气，好歹先听把事情原委弄清吧？", "facial": "serious"},
        50: {"dialogue": "很多恶魔一旦沉溺于战斗与贪欲，理性便很容易被傲慢蒙蔽。", "facial": "serious"},
        56: {"dialogue": "话虽直白，但她说的却在情在理。\\吉蒂内这次确实受了千叶不小的照拂。", "facial": "smile"},
        74: {"dialogue": "再不回暖和屋子里去，大伙儿都要被这暴雪冻僵咯。", "facial": "smile"},
        97: {"dialogue": "多亏了 Master 亲自出面才化解了这场危机……说实话，我打心底十分仰慕和信赖他♡", "facial": "shy", "distance": "near"},
        98: {"dialogue": "哈哈，被千叶这么认真称赞，反倒让我也有点受宠若惊了。", "facial": "smile"},
        106: {"dialogue": "你这位徒弟……脾气还真是又倔强又嘴硬啊。", "facial": "smile"},
        110: {"dialogue": "请别见怪呀，弗林斯虽然向来酷酷的，私底下其实最粘人护短，只是害羞不肯直说罢了。", "facial": "smile"},
        117: {"dialogue": "既然彼此都那么在意，作为缔结羁绊的主君，亲口把话说开不就好了？", "facial": "smile"},
        118: {"dialogue": "越是刻意哄她，那丫头反倒越要嘴硬端着呢……\\因为她在自尊上比谁都固执……", "facial": "smile"},
        119: {"dialogue": "她……？", "facial": "idle"},
        120: {"dialogue": "天呐……你们两位女孩子难道之间曾经……", "facial": "surprise"},
        121: {"dialogue": "哎呀，差点忘了说明。\\弗林斯曾是我最信赖的首席搭档，情同姐妹又格外较真。", "facial": "smile"},
        122: {"dialogue": "外人老爱把整天寸步不离守着我的她误当成严厉看守者，弄得像闹别扭的旧搭档一样……真是让 Master 见笑了。", "facial": "shy"},
        123: {"dialogue": "……（原来只是性格极度护主的冷艳师妹啊）", "facial": "smile", "screen_effect": "none"},
        124: {"dialogue": "难怪一直被她尊敬地唤作《女王》呢。", "facial": "idle"},
        125: {"dialogue": "原来只是闹别扭的前任护卫搭档呀！我还以为真有什么误会呢~", "facial": "smile"},
        126: {"dialogue": "这样能让人安心了吗？呵呵……还请别放在心上。", "facial": "smile"},
        128: {"dialogue": "那太好啦！千叶这么温柔大度，将来可一定要找到只宠爱你一人的可靠依靠——就像 Master 这样嘛！", "facial": "joy"},
        129: {"dialogue": "呵呵，能有 Master 在身旁照应，确实再安心不过呢♡", "facial": "shy"},
        139: {"dialogue": "既然解开了当年和千叶的旧结，往后可不许再冷冰冰端着架子咯！", "facial": "smile"},
        141: {"dialogue": "像你这种死要面子的傲娇冰山怎么行~ 还得学学怎么在 Master 面前坦率撒娇才对嘛！", "facial": "tempt"},
        147: {"dialogue": "确实……死要面子嘴硬不肯低头的笨丫头最容易错失良机了。", "facial": "smile"},
        150: {"dialogue": "哼，简直幼稚透顶。", "facial": "idle"},
        152: {"dialogue": "身为赫赫有名的女恶魔，连像样一点的主君追随阵营都没稳住……", "facial": "serious"},
        155: {"dialogue": "弗雷姐姐也会觉得窘迫吧？要是被丽莎甚至 Master 看见您现在这样……", "facial": "serious"},
        183: {"dialogue": "你和千叶……就打算一直这么冷战别扭下去吗？", "facial": "smile"},
        185: {"dialogue": "明明双方都那么关心彼此，早点顺着台阶和好不就好了？", "facial": "smile"},
        187: {"dialogue": "说到底，你心里根本一直都很在乎千叶这位重要之人吧。", "facial": "smile"},
        189: {"dialogue": "再继续嘴硬孤零零跑出去吹冷风，吃亏的可还是你自己哦。", "facial": "idle"},
        190: {"dialogue": "哼……瞧你这头头是道分析别人心事的模样，感情方面莫非意外地挺拿手？", "facial": "tempt"},
        191: {"dialogue": "谈不上什么专家，只是顺着真心说话罢了。", "facial": "smile"},
        192: {"dialogue": "哈哈哈！没想到平时看起来懒散的大魔王候补，嘴上还挺懂女孩子的心思嘛？", "facial": "joy"},
        193: {"dialogue": "那当然，不然怎么带得住一群性格各异的天子啊。", "facial": "smile"},
        194: {"dialogue": "连最难琢磨的女王陛下都能聊得这么融洽……怪不得千叶对你另眼相看。", "facial": "smile"},
        195: {"dialogue": "既然早就放不下，早点回去道个歉吧。以后可也有我这个共同据点罩着你们呢。", "facial": "smile"},
        196: {"dialogue": "少、少管闲事！本姑娘才不需要你顺路照顾！", "facial": "shy"},
        197: {"dialogue": "喂、走慢点啊傲娇冰山，前面冰坡路滑，别又独自迷路了！", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_2776(d):
    """[黑幕魔女洛奇主线交锋] 文道令身份校正 + 破除男主受虐 + 洛奇危险魅惑执念 (idx=2776/2783)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        5: {"dialogue": "该隐悬在半空低垂着头颅，宛如被丝线牵引着、沉睡在梦魇中的脆弱少女人偶。"},
        6: {"dialogue": "难道真是那位危险的魔女\\将圣女该隐强行转化成了天子……！", "facial": "serious"},
        7: {"dialogue": "干嘛一直窃窃私语呀~ 我可是最讨厌被最关注的 Master 晾在一旁不管的魔女哦♡", "facial": "tempt"},
        8: {"dialogue": "对我有任何好奇尽管直接来问吧，Master~\\对您，我向来知无不言呢♡", "facial": "smile", "distance": "near"},
        11: {"dialogue": "你从什么时候起和文道令联手了？从一开始就是冲着我布局接近的吗？", "facial": "serious"},
        12: {"dialogue": "猜错了一点点哦~\\和那位固执可爱的道令姐姐成为同盟，只是顺手搭的桥罢了。", "facial": "tempt"},
        13: {"dialogue": "真正花尽心思一步步等在这里设局的……从始至终都只为了引您亲自走进我的视线里呀♡", "facial": "smile", "distance": "near"},
        14: {"dialogue": "还有什么想问的吗，Master？您知道我等这单独直面您的一天，等了有多久吗……♡", "facial": "tempt", "distance": "near"},
        15: {"dialogue": "别跟这儿绕弯子转移注意力。对达菲动手的人——就是你吧，洛奇。", "facial": "angry"},
        16: {"dialogue": "没错呀♡！", "facial": "tempt", "distance": "toonear"},
        17: {"dialogue": "敢对我的天子下这种黑手……看来不给这位魔女一点教训是不行了！", "facial": "serious", "before_effect": "none"},
        19: {"dialogue": "哇哈~这么护短动怒的样子也很迷人呢♡\\不过心软护着每个人的你，其实和我一样孤独吧，Master？", "facial": "smile"},
        20: {"dialogue": "少揣测我的想法——！接招！", "facial": "angry"},
        21: {"dialogue": "还请手下留情、恪守礼节，暗影公子。", "facial": "serious"},
        23: {"dialogue": "唔……好厚重的防御结界，不愧是能挡在魔女身前的古武道令啊。", "facial": "serious", "before_effect": "none"},
        24: {"dialogue": "讨厌嘛，人家明明只想和 Master 好好贴近聊聊心事……为何偏偏要拔刀相向呢？", "facial": "sulky"},
        25: {"dialogue": "好了，文道令姐姐，可以停手了。", "facial": "serious", "distance": "near"},
        26: {"dialogue": "谨遵魔女大人指令。", "facial": "idle"},
        27: {"dialogue": "退下吧，别再阻挡我看向 Master 了。", "facial": "serious", "distance": "near"},
        29: {"dialogue": "好啦好啦，不打架了对不对？真不想把宝贵的时间浪费在无谓交锋上呀，Master♡", "facial": "tempt"},
        30: {"dialogue": "我无意与文道令纠缠。这场闹剧的元凶从头到尾只有你一人。", "facial": "serious"},
        31: {"dialogue": "真要和人家动真格呀？明明我对您一片炽热真心……\\可真是绝情又迷人的主宰呢。", "facial": "tempt"},
        32: {"dialogue": "要不仔细考虑一下站到我这边如何？要是让您受了一丁点损伤，我可是会心疼得发疯的哦♡", "facial": "shy", "distance": "near"},
        33: {"dialogue": "别自说自话。在我救回达菲之前，你的盘算休想得逞。", "facial": "serious", "distance": "near"},
        37: {"dialogue": "别把话说得那么决绝嘛，您知道当初传出您出事时，我有多不安吗……", "facial": "sulky"},
        38: {"dialogue": "我可是特地为您一个人备下了整座舞台的惊喜呢~ 来嘛，再多留下来陪我玩一会儿好不好？♡", "facial": "tempt"},
        43: {"dialogue": "真让人舍不得放您离开呢~……不想知道这只黄金巨茧里面，到底为 Master 唤醒了怎样一份惊喜吗？♡", "facial": "smile"},
        46: {"dialogue": "动达菲一根手指试试看——我不会放过你。", "facial": "angry"},
        47: {"dialogue": "放心好啦，我对小丫头片子哪有多余兴致？我的视线自始至终都只锁定着 Master 一人呀。\\现在，为您揭晓下一幕……", "facial": "tempt"},
        50: {"dialogue": "听到洛奇的低声呼唤，悬浮半空的该隐缓缓抬起略显迷茫的双眸，安静地望向下方。", "facial": "idle"},
        53: {"dialogue": "少女纤细的身影被轻巧送至巨茧门扉之前，黑紫色的触须随之悄然停息。", "facial": "idle"},
        54: {"dialogue": "紧接着巨茧大门无声裂开，一道熟悉的少女身影从中缓步走来。", "facial": "idle"},
        56: {"dialogue": "好久不见啦，亲爱的姐姐大人……最近过得还好吗？", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)


def remaster_994(d):
    """[终局梦境对决] 黑幕魔女洛奇对 Master 独有执念重制 (idx=994)"""
    p1 = d["phase1"]
    patch_phase(p1, {
        2: {"dialogue": "仔细听好了，亲爱的 Master……你在某个宿命交错的瞬间，已经握住了扭转过去、现在与未来的权柄♡", "facial": "tempt"},
        11: {"dialogue": "说到底，这座乐园难道不正是你凭私心编织出的幻梦吗？", "facial": "serious"},
        12: {"dialogue": "也许是吧~ 那又有什么关系呢？只要能把您永远留在我看得见的身边，这里就是唯一的现实♡", "facial": "tempt", "distance": "near"},
        13: {"dialogue": "我耗尽心血以如意珠重塑整片大地，第一时间便将您亲手奉作仅次于我的执政主宰……", "facial": "smile"},
        14: {"dialogue": "甚至连桀骜的弗雷与伊芙我都一并纳入掌控，只为您扫平一切后顾之忧。", "facial": "tempt"},
        15: {"dialogue": "放手吧，洛奇。假象再美好，我也必须亲手走回属于大家的现实。", "facial": "serious"},
        16: {"dialogue": "真是固执得让人又恨又爱呀，Master……这里明明满溢着只属于您的幸福呢！", "facial": "sulky"},
        18: {"dialogue": "别用这种幻影动摇我——我知道你们都在等我回去。", "facial": "serious"},
        20: {"dialogue": "丽莎，我知道真实世界的你们一定在相信着我。", "facial": "serious"},
        21: {"dialogue": "可恶的 Master，要是离开这个温柔的梦，外面连我们都可能保护不了吧！", "facial": "cry"},
        22: {"dialogue": "不会的……我向你们保证，无论付出什么代价都不会丢下达菲。", "facial": "serious"},
        26: {"dialogue": "莫娜、丽莎、达菲……我从来没打算和你们中的任何一人诀别。", "facial": "serious"},
        27: {"dialogue": "留下吧，Master~ 在我为您亲手准备的理想乡里，哪怕相伴度过千年万载，一切都会化作最甜蜜的真实。", "facial": "tempt", "distance": "near"},
        38: {"dialogue": "你在算计些什么，洛奇……你比谁都清楚这不是长久之计。", "facial": "serious", "distance": "near"},
        39: {"dialogue": "笨蛋……因为从最初见到您的那一刻起，我就只想把您彻底据为己有啊♡", "facial": "shy", "distance": "near"},
        40: {"dialogue": "你不是一开始只打算利用我来承载如意珠的力量吗？", "facial": "serious"},
        41: {"dialogue": "哎呀，被揭穿啦~ 不过那早就只是微不足道的借口了。如今您才是我最无可替代、唯独想紧紧拥入怀里的挚爱呀♡", "facial": "tempt", "distance": "face"},
        42: {"dialogue": "少说这种迷惑人心的甜蜜话术。\\现实里大家遭受的一切痛苦，可不会凭空一笔勾销。", "facial": "serious", "distance": "near"},
        43: {"dialogue": "那是旧世界的残酷罢了，不是在这里。\\在那里您操劳得连头发都要熬白了……", "facial": "sulky"},
        44: {"dialogue": "而只要您肯留在我身边，每个人都能露出笑容……您也理应被我好好宠爱才对啊♡", "facial": "tempt", "distance": "near"},
        45: {"dialogue": "难道您心里……就没有一丝想只属于我、留在这里的悸动吗？♡", "facial": "shy", "distance": "face"},
        46: {"dialogue": "……（哪怕是最疯狂的执念，也是真情实感的重量）", "facial": "serious"},
        47: {"dialogue": "留下来陪我好不好，Master？不只是您的助手们，连我整颗心与全部王权都交到您手上……", "facial": "shy", "distance": "near"},
        49: {"dialogue": "不仅是莫娜、丽莎和达菲……其实伊芙和许许多多同伴，全都在一心仰慕、盼望着 Master 呢♡", "facial": "smile"},
        50: {"dialogue": "达菲才不是敬仰那种客套话呢……达菲是真心超级最喜欢最离不开 Master 啦~！", "facial": "joy", "distance": "near"},
        51: {"dialogue": "正因为如此，我才更不能辜负与阿罗汉、与所有等待着我的人许下的誓言。", "facial": "serious"},
        55: {"dialogue": "所以……抱歉了，洛奇。真实世界中等待我带回家的羁绊，我一个也不会放弃。", "facial": "serious"},
        60: {"dialogue": "萨洛斯？终于到现实世界的这一刻了吗。", "facial": "serious"},
        66: {"dialogue": "等着吧……等我平定外头的风波，总有一天会让你也能在真实的光明下露出会心一笑。", "facial": "smile"},
    })
    sanitize_weak_mc_staging(p1)
