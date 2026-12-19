import re
from textwrap import dedent
from typing import List, Tuple

from nonebot import on_command, on_endswith, on_regex
from nonebot.adapters.onebot.v11 import (
    GroupMessageEvent,
    Message,
    MessageEvent,
    MessageSegment,
)
from nonebot.params import CommandArg, Endswith, RegexMatched

from ..config import SONGS_PER_PAGE, diffs, maiconfig
from ..libraries.image import text_to_bytes_io
from ..libraries.render_cooldown import check_message_cooldown, cooldown_notice
from ..libraries.su_stats import _su_record
from ..libraries.maimaidx_model import Alias, AliasStatus
from ..libraries.maimaidx_music import guess, mai, maiApi
from ..libraries.maimaidx_music_info import draw_music_info

search_music        = on_command('查歌', aliases={'search'}, block=True)
search_base         = on_command('定数查歌', aliases={'search base'}, block=True)
search_bpm          = on_command('bpm查歌', aliases={'search bpm'}, block=True)
search_artist       = on_command('曲师查歌', aliases={'search artist'}, block=True)
search_charter      = on_command('谱师查歌', aliases={'search charter'}, block=True)
search_alias_song   = on_endswith(('是什么歌', '是啥歌'), block=False)  # 尾锚定非全句：普通聊天句尾「……是什么歌」会命中，block=True 会静默吞掉 p>1 链（coach/economy/welcome）；防刷屏走冷却守卫
# \b 词边界替代 ^ 行首锚定：消息以 @ 段开头时（如 "@bot id 11630"，含卡片按钮
# 回发场景），完整消息串带 CQ 前缀，^id 永远匹配不上导致指令静默无响应。
query_chart         = on_regex(r'\bid\s?([0-9]+)\s*$', re.IGNORECASE, block=False)  # 仅尾锚定：任意句子以「id 123」收尾即误伤，不吞链；防刷屏走冷却守卫


async def _song_guess_message(music, user_id: int) -> Message:
    return Message("你要找的是不是：") + await draw_music_info(music, user_id)


def song_level(ds1: float, ds2: float) -> List[Tuple[str, str, float, str]]:
    """
    查询定数范围内的乐曲
    
    Params:
        `ds1`: 定数下限
        `ds2`: 定数上限
    Return:
        `result`: 查询结果
    """
    result: List[Tuple[str, str, float, str]] = []
    music_data = mai.total_list.filter(ds=(ds1, ds2))
    for music in sorted(music_data, key=lambda x: int(x.id)):
        if int(music.id) >= 100000:
            continue
        for i in music.diff:
            result.append((music.id, music.title, music.ds[i], diffs[i]))
    return result


@search_music.handle()
async def _(event: GroupMessageEvent, message: Message = CommandArg()):
    _cd_left = check_message_cooldown(event, 'search_music', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_music.finish(cooldown_notice(_cd_left), reply_message=True)
    name = message.extract_plain_text().strip()
    page = 1
    if not name:
        await search_music.finish('请输入关键词', reply_message=True)
    await _su_record("曲目检索", trigger_user=event.user_id, trigger_group=getattr(event, "group_id", None))
    result = mai.total_list.filter(title_search=name)
    if len(result) == 0:
        await search_music.finish(
            '没有找到这样的乐曲。\n※ 如果是别名请使用「xxx是什么歌」指令进行查询。', 
            reply_message=True
        )
    if len(result) == 1:
        await search_music.finish(
            await draw_music_info(result.random(), event.user_id)
        )
    
    search_result = ''
    result.sort(key=lambda i: int(i.id))
    for i, music in enumerate(result):
        if (page - 1) * SONGS_PER_PAGE <= i < page * SONGS_PER_PAGE:
            search_result += f'{f"「{music.id}」":<7} {music.title}\n'
    search_result += (
        f'第「{page}」页，'
        f'共「{len(result) // SONGS_PER_PAGE + 1}」页。'
        '请使用「id xxxxx」查询指定曲目。'
    )
    await search_music.finish(
        MessageSegment.image(text_to_bytes_io(search_result)), 
        reply_message=True
    )


@search_base.handle()
async def _(event: MessageEvent, message: Message = CommandArg()):
    _cd_left = check_message_cooldown(event, 'search_base', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_base.finish(cooldown_notice(_cd_left), reply_message=True)
    args = message.extract_plain_text().strip().split()
    if len(args) > 2 or len(args) == 0:
        await search_base.finish(
            dedent('''
                命令格式：
                定数查歌 「定数」「页数」
                定数查歌 「定数下限」「定数上限」「页数」
            ''')
        )
    page = 1
    if len(args) == 1:
        ds1, ds2 = args[0], args[0]
    elif len(args) == 2:
        if '.' in args[1]:
            ds1, ds2 = args
        else:
            ds1, ds2 = args[0], args[0]
            page = args[1]
    else:
        ds1, ds2, page = args
    page = int(page)
    result = song_level(float(ds1), float(ds2))
    if not result:
        await search_base.finish('没有找到这样的乐曲。', reply_message=True)
    
    search_result = ''
    for i, _result in enumerate(result):
        id, title, ds, diff = _result
        if (page - 1) * SONGS_PER_PAGE <= i < page * SONGS_PER_PAGE:
            search_result += f'{f"「{id}」":<7}{f"「{diff}」":<11}{f"「{ds}」"} {title}\n'
    search_result += (
        f'第「{page}」页，'
        f'共「{len(result) // SONGS_PER_PAGE + 1}」页。'
        '请使用「id xxxxx」查询指定曲目。'
    )
    await search_base.finish(
        MessageSegment.image(text_to_bytes_io(search_result)), 
        reply_message=True
    )


@search_bpm.handle()
async def _(event: MessageEvent, message: Message = CommandArg()):
    _cd_left = check_message_cooldown(event, 'search_bpm', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_bpm.finish(cooldown_notice(_cd_left), reply_message=True)
    if isinstance(event, GroupMessageEvent) and str(event.group_id) in guess.Group:
        await search_bpm.finish('本群正在猜歌，不要作弊。', reply_message=True)
    args = message.extract_plain_text().strip().split()
    page = 1
    if len(args) == 1:
        result = mai.total_list.filter(bpm=int(args[0]))
    elif len(args) == 2:
        if (bpm := int(args[0])) > int(args[1]):
            page = int(args[1])
            result = mai.total_list.filter(bpm=bpm)
        else:
            result = mai.total_list.filter(bpm=(bpm, int(args[1])))
    elif len(args) == 3:
        result = mai.total_list.filter(bpm=(int(args[0]), int(args[1])))
        page = int(args[2])
    else:
        await search_bpm.finish(
            '命令格式：\nbpm查歌 「bpm」\nbpm查歌 「bpm下限」「bpm上限」「页数」', 
            reply_message=True
        )
    if not result:
        await search_bpm.finish('没有找到这样的乐曲。', reply_message=True)
    
    search_result = ''
    page = max(min(page, len(result) // SONGS_PER_PAGE + 1), 1)
    result.sort(key=lambda x: int(x.basic_info.bpm))
    
    for i, m in enumerate(result):
        if (page - 1) * SONGS_PER_PAGE <= i < page * SONGS_PER_PAGE:
            search_result += f'{f"「{m.id}」":<7}{f"「BPM {m.basic_info.bpm}」":<9} {m.title} \n'
    search_result += (
        f'第「{page}」页，'
        f'共「{len(result) // SONGS_PER_PAGE + 1}」页。'
        '请使用「id xxxxx」查询指定曲目。'
    )
    await search_bpm.finish(
        MessageSegment.image(text_to_bytes_io(search_result)), 
        reply_message=True
    )


@search_artist.handle()
async def _(event: MessageEvent, message: Message = CommandArg()):
    _cd_left = check_message_cooldown(event, 'search_artist', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_artist.finish(cooldown_notice(_cd_left), reply_message=True)
    if isinstance(event, GroupMessageEvent) and str(event.group_id) in guess.Group:
        await search_artist.finish('本群正在猜歌，不要作弊。', reply_message=True)
    args = message.extract_plain_text().strip().split()
    page = 1
    if len(args) == 1:
        name = args[0]
    elif len(args) == 2:
        name = args[0]
        if args[1].isdigit():
            page = int(args[1])
        else:
            await search_artist.finish('命令格式：\n曲师查歌「曲师名称」「页数」', reply_message=True)
    else:
        await search_artist.finish('命令格式：\n曲师查歌「曲师名称」「页数」', reply_message=True)

    result = mai.total_list.filter(artist_search=name)
    if not result:
        await search_artist.finish('没有找到这样的乐曲。', reply_message=True)

    search_result = ''
    page = max(min(page, len(result) // SONGS_PER_PAGE + 1), 1)
    for i, m in enumerate(result):
        if (page - 1) * SONGS_PER_PAGE <= i < page * SONGS_PER_PAGE:
            search_result += f'{f"「{m.id}」":<7}{f"「{m.basic_info.artist}」"} - {m.title}\n'
    search_result += (
        f'第「{page}」页，'
        f'共「{len(result) // SONGS_PER_PAGE + 1}」页。'
        '请使用「id xxxxx」查询指定曲目。'
    )
    await search_artist.finish(
        MessageSegment.image(text_to_bytes_io(search_result)), 
        reply_message=True
    )


@search_charter.handle()
async def _(event: MessageEvent, message: Message = CommandArg()):
    _cd_left = check_message_cooldown(event, 'search_charter', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_charter.finish(cooldown_notice(_cd_left), reply_message=True)
    if isinstance(event, GroupMessageEvent) and str(event.group_id) in guess.Group:
        await search_bpm.finish('本群正在猜歌，不要作弊。', reply_message=True)
    args = message.extract_plain_text().strip().split()
    page = 1
    if len(args) == 1:
        name = args[0]
    elif len(args) == 2:
        name = args[0]
        if args[1].isdigit():
            page = int(args[1])
        else:
            await search_charter.finish('命令格式：\n谱师查歌「谱师名称」「页数」', reply_message=True)
    else:
        await search_charter.finish('命令格式：\n谱师查歌「谱师名称」「页数」', reply_message=True)
    
    result = mai.total_list.filter(charter_search=name)
    if not result:
        await search_charter.finish('没有找到这样的乐曲。', reply_message=True)
    
    search_result = ''
    page = max(min(page, len(result) // SONGS_PER_PAGE + 1), 1)
    for i, m in enumerate(result):
        if (page - 1) * SONGS_PER_PAGE <= i < page * SONGS_PER_PAGE:
            diff_charter = zip([diffs[d] for d in m.diff], [m.charts[d].charter for d in m.diff])
            diff_parts = [
                f"{f'「{d}」':<9}{f'「{c}」'}"
                for d, c in diff_charter
            ]
            diff_str = " ".join(diff_parts)
            line = f"{f'「{m.id}」':<7}{diff_str} {m.title}\n"
            search_result += line
    search_result += (
        f'第「{page}」页，'
        f'共「{len(result) // SONGS_PER_PAGE + 1}」页。'
        '请使用「id xxxxx」查询指定曲目。'
    )
    await search_charter.finish(
        MessageSegment.image(text_to_bytes_io(search_result)), 
        reply_message=True
    )


@search_alias_song.handle()
async def _(event: MessageEvent, end: str = Endswith()):
    _cd_left = check_message_cooldown(event, 'search_alias_song', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await search_alias_song.finish(cooldown_notice(_cd_left), reply_message=True)
    name = event.get_plaintext().lower()[0:-len(end)].strip()
    error_msg = (
        f'未找到别名为「{name}」的歌曲\n'
        '※ 可以使用「添加别名」指令给该乐曲添加别名\n'
        '※ 如果是歌名的一部分，请使用「查歌」指令查询。'
    )
    # 别名
    alias_data = None
    name_lower = name.lower()
    matched = [(sid, aliases) for sid, aliases in mai.total_alias_list.items()
               if name_lower in [a.lower() for a in aliases]
               or any(name_lower in a.lower() for a in aliases)]
    if matched:
        alias_data = []
        for sid, aliases in matched:
            music = mai.total_list.by_id(sid)
            if not music:
                continue
            alias_data.append(Alias(SongID=int(sid), Name=music.title, Alias=aliases))
        # 按关联性排序：精确匹配 > 别名开头匹配 > 子串匹配
        alias_data.sort(key=lambda x: (
            -(name_lower in [a.lower() for a in x.Alias]),
            -any(a.lower().startswith(name_lower) for a in x.Alias),
            x.SongID
        ))
    if not alias_data:
        obj = await maiApi.get_songs(name)
        if obj:
            if type(obj[0]) == AliasStatus:
                msg = f'未找到别名为「{name}」的歌曲，但找到与此相同别名的投票：\n'
                for _s in obj:
                    msg += f'- {_s.Tag}\n    ID {_s.SongID}: {name}\n'
                msg += f'※ 可以使用指令「同意别名 XXXXX」进行投票'
                await search_alias_song.finish(msg.strip(), reply_message=True)
            else:
                alias_data = obj
    if alias_data:
        if len(alias_data) != 1:
            msg = f'找到{len(alias_data)}个相同别名的曲目：\n'
            for songs in alias_data:
                msg += f'{songs.SongID}：{songs.Name}\n'
            msg += '※ 请使用「id xxxxx」查询指定曲目'
            await search_alias_song.finish(msg.strip(), reply_message=True)
        else:
            music = mai.total_list.by_id(str(alias_data[0].SongID))
            if music:
                msg = await _song_guess_message(music, event.user_id)
            else:
                msg = error_msg
            await search_alias_song.finish(msg, reply_message=True)
    
    # id
    if name.isdigit() and (music := mai.total_list.by_id(name)):
        await search_alias_song.finish(await _song_guess_message(music, event.user_id), reply_message=True)
    if search_id := re.search(r'^id([0-9]*)$', name, re.IGNORECASE):
        music = mai.total_list.by_id(search_id.group(1))
        if music:
            await search_alias_song.finish(await _song_guess_message(music, event.user_id), reply_message=True)
    
    # 标题
    result = mai.total_list.filter(title_search=name)
    if len(result) == 0:
        await search_alias_song.finish(error_msg, reply_message=True)
    elif len(result) == 1:
        await search_alias_song.finish(
            await _song_guess_message(result.random(), event.user_id),
            reply_message=True,
        )
    elif len(result) < 50:
        msg = f'未找到别名为「{name}」的歌曲，但找到「{len(result)}」个相似标题的曲目：\n'
        for music in sorted(result, key=lambda x: int(x.id)):
            msg += f'{f"「{music.id}」":<7} {music.title}\n'
        msg += '请使用「id xxxxx」查询指定曲目。'
        await search_alias_song.finish(msg.strip(), reply_message=True)
    else:
        await search_alias_song.finish(
            f'结果过多「{len(result)}」条，请缩小查询范围。', 
            reply_message=True
        )


@query_chart.handle()
async def _(event: MessageEvent, match = RegexMatched()):
    _cd_left = check_message_cooldown(event, 'query_chart', maiconfig.render_cooldown_seconds)
    if _cd_left is not None:
        await query_chart.finish(cooldown_notice(_cd_left), reply_message=True)
    id = match.group(1)
    music = mai.total_list.by_id(id)
    if not music:
        msg = f'未找到ID「{id}」的乐曲'
    else:
        msg = await draw_music_info(music, event.user_id)
    await query_chart.finish(msg)
