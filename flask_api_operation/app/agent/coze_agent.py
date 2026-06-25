import sys
import os
# 任何包都可以导入该文件下的内容,方便测试
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
from cozepy import COZE_CN_BASE_URL
from cozepy import Coze, TokenAuth, Message

# 读取环境变量
load_dotenv()

# 热词搜索
def hot_topic(question: str) -> str:
    # Coze令牌
    token = os.getenv("COZE_TOKEN")

    # 创建Coze实例
    coze = Coze(auth=TokenAuth(token), base_url=COZE_CN_BASE_URL)

    # BotID
    bot_id = os.getenv("BOT_ID_TOPIC")
    # 用户ID
    user_id = os.getenv("USER_ID")

    # 向扣子 bot 发送消息并等待完整回答
    chat_poll = coze.chat.create_and_poll(
        bot_id=bot_id, 
        user_id=user_id, 
        additional_messages=[
            Message.build_user_question_text(question)
        ]
    )

    # 提取最终结果
    final_answer = ""
    for message in chat_poll.messages:
        if message.type == "answer":
            final_answer += message.content
    
    return final_answer

# 根据标题进行内容创作
def content_creation(title_text: str) -> str:
    # Coze令牌
    token = os.getenv("COZE_TOKEN")
    # 创建Coze实例
    coze = Coze(auth=TokenAuth(token), base_url=COZE_CN_BASE_URL)

    # BotID
    bot_id = os.getenv("BOT_ID_CONTENT")
    # 用户ID
    user_id = os.getenv("USER_ID")

    # 向扣子 bot 发送消息并等待完整回答
    chat_poll = coze.chat.create_and_poll(
        bot_id=bot_id, 
        user_id=user_id, 
        additional_messages=[
            Message.build_user_question_text(title_text)
        ]
    )

    # 提取最终结果
    final_answer = ""
    for message in chat_poll.messages:
        if message.type == "answer":
            final_answer += message.content
    
    return final_answer


# 根据小红书笔记URL提取笔记数据（浏览量、点赞量、收藏量等）
def fetch_xhs_note(xhs_url: str) -> str:
    """调用 Coze 智能体获取小红书笔记的互动数据"""
    token = os.getenv("COZE_TOKEN")
    coze = Coze(auth=TokenAuth(token), base_url=COZE_CN_BASE_URL)

    bot_id = os.getenv("BOT_ID_XHS_STAT")
    user_id = os.getenv("USER_ID")

    chat_poll = coze.chat.create_and_poll(
        bot_id=bot_id,
        user_id=user_id,
        additional_messages=[
            Message.build_user_question_text(xhs_url),
        ],
    )

    final_answer = ""
    for message in chat_poll.messages:
        if message.type == "answer":
            final_answer = message.content
    return final_answer
