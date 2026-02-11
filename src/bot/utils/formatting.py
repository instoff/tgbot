from aiogram.types import Message
from aiogram.utils.text_decorations import markdown_decoration
from aiogram.enums import MessageEntityType

def get_markdown_text(message: Message) -> str:
    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []
    
    if not entities:
        return markdown_decoration.quote(text)

    utf16_text = text.encode("utf-16-le")
    
    def get_segment(start_offset, length):
        start_byte = start_offset * 2
        end_byte = (start_offset + length) * 2
        return utf16_text[start_byte:end_byte].decode("utf-16-le")

    entities = sorted(entities, key=lambda e: e.offset)
    
    result = ""
    current_offset = 0
    
    for entity in entities:
        if entity.offset > current_offset:
            segment_len = entity.offset - current_offset
            segment = get_segment(current_offset, segment_len)
            result += markdown_decoration.quote(segment)
            
        content = get_segment(entity.offset, entity.length)
        
        if entity.type == MessageEntityType.BOLD:
            result += f"*{markdown_decoration.quote(content)}*"
        elif entity.type == MessageEntityType.ITALIC:
            result += f"_{markdown_decoration.quote(content)}_"
        elif entity.type == MessageEntityType.UNDERLINE:
            result += f"__{markdown_decoration.quote(content)}__"
        elif entity.type == MessageEntityType.STRIKETHROUGH:
            result += f"~{markdown_decoration.quote(content)}~"
        elif entity.type == MessageEntityType.SPOILER:
            result += f"||{markdown_decoration.quote(content)}||"
        elif entity.type == MessageEntityType.CODE:
            result += f"`{markdown_decoration.quote(content)}`"
        elif entity.type == MessageEntityType.PRE:
            language = entity.language or ""
            result += f"```{language}\n{content}\n```"
        elif entity.type == MessageEntityType.TEXT_LINK:
            result += f"[{markdown_decoration.quote(content)}]({entity.url})"
        elif entity.type == MessageEntityType.TEXT_MENTION:
            result += f"[{markdown_decoration.quote(content)}](tg://user?id={entity.user.id})"
        elif entity.type == MessageEntityType.BLOCKQUOTE:
             quoted_lines = [f">{markdown_decoration.quote(line)}" for line in content.splitlines()]
             result += "\n".join(quoted_lines) + "\n"
        elif entity.type == MessageEntityType.CUSTOM_EMOJI:
             result += f"![{markdown_decoration.quote(content)}](tg://emoji?id={entity.custom_emoji_id})"
        else:
             result += markdown_decoration.quote(content)
             
        current_offset = entity.offset + entity.length
        
    total_len = len(utf16_text) // 2
    if current_offset < total_len:
        segment = get_segment(current_offset, total_len - current_offset)
        result += markdown_decoration.quote(segment)
        
    return result
