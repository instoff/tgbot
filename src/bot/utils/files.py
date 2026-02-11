import io
import csv

def generate_logs_csv(logs: list, action_map: dict) -> io.BytesIO:
    file_buffer = io.BytesIO()
    text_buffer = io.StringIO()
    writer = csv.writer(text_buffer)
    
    writer.writerow(["ID", "Время (UTC)", "Действие", "ID Пользователя", "Имя", "ID Чата", "Название Чата", "Целевой ID", "Детали"])
    
    for log, user, chat in logs:
        user_name = ""
        if user:
            user_name = f"{user.full_name or ''} ({user.username or ''})"
        
        chat_title = chat.title if chat else ""
        
        writer.writerow([
            log.id,
            log.created_at.isoformat(),
            action_map.get(log.action, log.action),
            log.user_id,
            user_name,
            log.target_chat_id or "",
            chat_title,
            log.target_user_id or "",
            log.details or ""
        ])
    
    file_buffer.write(text_buffer.getvalue().encode('utf-8-sig'))
    file_buffer.seek(0)
    return file_buffer

def generate_logs_txt(logs: list, action_map: dict) -> io.BytesIO:
    file_buffer = io.BytesIO()
    lines = []
    
    for log, user, chat in logs:
        user_str = f"{log.user_id}"
        if user:
            user_str += f" | {user.full_name or ''} @{user.username or ''}"
        
        action = action_map.get(log.action, log.action)
        time_str = log.created_at.strftime("%Y-%m-%d %H:%M:%S")
        
        lines.append(f"[{time_str}] {action} (исп. {user_str})")
        
        if log.target_chat_id:
            chat_info = f"{log.target_chat_id}"
            if chat:
                chat_info += f" ({chat.title})"
            lines.append(f"   📍 Чат: {chat_info}")
            
        if log.target_user_id:
            lines.append(f"   👤 Цель: {log.target_user_id}")
            
        if log.details:
            lines.append(f"   📝 Детали: {log.details}")
            
        lines.append("-" * 40)
        
    file_buffer.write("\n".join(lines).encode('utf-8'))
    file_buffer.seek(0)
    return file_buffer
