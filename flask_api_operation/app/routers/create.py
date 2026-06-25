# 生成运营内容所用的API
import asyncio
import functools
import json
import logging
import os
import re
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, Path as PathParam, Query, UploadFile
from pydantic import BaseModel

from app.agent.coze_agent import hot_topic, content_creation
from app.agent.qwen_agent import generate_cover_prompt, generate_image
from app.models import AIModel, MaterialImage, MaterialText, PublishImage, PublishRecord, Section, Style, Title, TitleImage, XhsAccount
from app.routers.auth import get_current_user_id
from app.util.upload import upload_image, upload_image_from_url
from app.util.xhs_publish import publish_xhs_note

logger = logging.getLogger(__name__)

# 创建路由实例
router = APIRouter(prefix="/create", tags=["create"])

# 定义请求模型（根据主题生成题目）
class CreateByThemeBody(BaseModel):
    theme: str

# 处理Agent返回的文本，提取其中的JSON
def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if match:
        text = match.group(1).strip()
    return json.loads(text)

# 根据主题调用Agent生成板块，标题，解析后写入数据库并返回
@router.post("/start")
async def create_by_theme(
    body: CreateByThemeBody, 
    user_id: int = Depends(get_current_user_id)
):
    # 验证输入的主题是否为空
    theme = (body.theme or "").strip()
    if not theme:
        return {"code": 400, "message": "请输入主题","data": None}

    # 调用Coze生成板块与标题
    try:
        raw = hot_topic(theme)
    except Exception as e:
        return {"code": 500, "message": f"调用 agent 失败: {e}", "data": None}

    # 解析Coze返回的JSON
    try:
        data = _extract_json(raw)
    except Exception as e:
        return {"code": 500, "message": f"解析agent返回结果失败: {e}", "data": None}

    # 验证返回格式是否正确
    if not isinstance(data, dict):
        return {"code": 500, "message": "agent返回格式异常", "data": None}

    # 存储板块数据
    sections_out = []
    # 遍历返回的板块与标题
    for section_name,title_list in data.items():
        # 验证板块名称和标题列表是否为空
        if not section_name or not isinstance(title_list, list):
            continue

        # 将板块数据写入数据库
        section = await Section.create(
            user_id=user_id,
            source_name= theme if theme else None,
            name = section_name,
            created_at = datetime.now()
        )

        # 存储标题数据
        title_out = []
        # 遍历标题列表和排序序号
        for sort_order,title_text in enumerate(title_list,start=1):
            # 验证标题是否为字符串
            if not isinstance(title_text, str):
                title_text = str(title_text)
            
            # 将标题数据写入数据库
            title_row = await Title.create(
                section_id = section.id,
                title = title_text,
                sort_order = sort_order,
                created_at = datetime.now()
            )
            # 存储标题数据
            title_out.append({
                "id": title_row.id,
                "title": title_row.title,
                "content": title_row.content,
                "status": title_row.status,
                "sort_order": title_row.sort_order,
                "created_at": title_row.created_at
            })
        
        # 存储板块数据
        sections_out.append({
            "id": section.id,
            "name": section.name,
            "created_at": section.created_at,
            "titles": title_out
        })
    # 返回结果
    return {"code": 200, "message": "成功", "data": {"sections": sections_out}}


# 检索当前用户已有主题列表，可选关键词过滤
@router.get("/themes")
async def list_themes(
    keyword: str | None= Query(None),
    user_id: int = Depends(get_current_user_id)
):
    # 从数据库中查找该用户的所有生成过的板块数据
    sections = await Section.filter(user_id=user_id).values_list("source_name",flat=True);
    # 去重，得到主题数据
    themes = list(set(sections))

    # 如果有keyword参数，进行关键词过滤
    if keyword:
        kw = (keyword or "").lower()
        themes = [t for t in themes if kw in t.lower()]
    # 对主题列表进行排序
    themes.sort()

    # 返回数据
    return {"code": 200, "message": "成功", "data": {"themes": themes}}


# 按主题名从数据库加载已经生成的标题，返回格式与 /start 一致，便于前端复用
@router.get("/load")
async def load_by_theme(
    theme: str = Query(...), # 必填
    user_id: int = Depends(get_current_user_id)
):
    # 验证主题是否为空
    if not theme:
        return {"code": 400, "message": "主题不能为空","data": None}

    # 根据用户 + 主题查询板块
    sections = await Section.filter(user_id=user_id, source_name=theme).order_by("id")

    # 提取板块的ID列表
    section_ids = [section.id for section in sections]

    # 根据板块ID查询标题
    titles = await Title.filter(section_id__in=section_ids).order_by("section_id", "sort_order")

    # 封装成一个列表
    # 创建一个字典，key是板块id，value是该板块下的标题列表
    titles_by_sec = {}
    # 遍历标题列表，将标题按照板块id分组
    for title in titles:
        titles_by_sec.setdefault(title.section_id, []).append(title)
    
    # 创建一个列表，用于存储板块数据
    sections_out = []
    # 遍历板块列表，将板块数据和标题数据组装成一个字典
    for section in sections:
        titles_out = [
            {
                "id": title.id,
                "title": title.title,
                "content": title.content,
                "status": title.status,
                "sort_order": title.sort_order,
                "created_at": title.created_at
            }
            # 获取该板块下的所有标题
            for title in titles_by_sec.get(section.id, [])
        ]
        sections_out.append({
            "id": section.id,
            "name": section.name,
            "created_at": section.created_at,
            "titles": titles_out
        })

    # 返回数据
    return {
        "code": 200, 
        "message": "成功", 
        "data": {"sections": sections_out}
    }

# 请求体，根据标题生成内容
class CreateCopyBody(BaseModel):
    title_text: str              # 标题文本
    title_id: int | None = None  # 标题ID

# 根据选中的标题，调用内容创作Agent，返回生成的文案
@router.post("/copy")
async def create_copy(
    body: CreateCopyBody,
    user_id: int = Depends(get_current_user_id)
):
    # 验证标题文本是否为空
    title_text = (body.title_text or "").strip()
    if not title_text:
        return {"code": 400, "message": "请传入标题","data": None}

    # 调用Coze智能体生成文案
    try:
        content = content_creation(title_text)
    except Exception as e:
        return {"code": 500, "message": f"调用 agent 失败: {e}", "data": None}

    # 如果传入了标题id，将文案写入该标题的content字段，并将状态更新为1（已生成）
    if body.title_id:
        title = await Title.get(id=body.title_id).first()
        if title:
            title.content = content if content else None
            title.status = "1"
            await title.save()

    # 返回结果
    return {
        "code": 200, 
        "message": "成功", 
        "data": {"content": content}
    }

# 查找数据库中的标题详情
@router.get("/title/{title_id}")
async def get_title_detail(
    # 标题ID，必填
    title_id: int = PathParam(...,description="标题ID"),
    user_id: int = Depends(get_current_user_id)
):
    # 根据标题ID查询标题
    title = await Title.get(id=title_id).first()

    # 如果标题不存在，返回错误信息
    if not title:
        return {"code": 400, "message": "标题不存在","data": None}

    # 根据标题ID查询板块
    section = await Section.get(id=title.section_id).first()

    # 如果板块不存在或者板块不属于当前登录用户，返回错误信息
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权访问该标题","data": None}

    # 返回标题详情
    return {
        "code": 200,
        "message": "成功",
        "data": {
            "id": title.id,
            "title": title.title,
            "content": title.content,
            "status": title.status,
            "view_count": title.view_count,
            "like_count": title.like_count,
        }
    }


# 请求体，保存文案
class SaveCopyBody(BaseModel):
    content: str = ""

# 保存文案，用于文案编导步骤，编辑文案后保存到数据库
@router.post("/save-copy")
async def save_copy(
    title_id: int = Query(...,description="标题ID"),
    body: SaveCopyBody = Body(...),
    user_id: int = Depends(get_current_user_id)
):
    # 根据标题ID查询标题
    title = await Title.get(id=title_id).first()

    # 如果标题不存在，返回错误信息
    if not title:
        return {"code": 400, "message": "标题不存在","data": None}

    # 根据标题ID查询板块
    section = await Section.get(id=title.section_id).first()

    # 如果板块不存在或者板块不属于当前登录用户，返回错误信息
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权访问该标题","data": None}
    
    # 更新标题的文案
    title.content = body.content if body.content else None
    await title.save()

    # 返回结果
    return {
        "code": 200,
        "message": "成功",
        "data": {"id": title.id}
    }

# 获取风格列表
@router.get("/styles")
async def get_style_list(
    user_id: int = Depends(get_current_user_id)
):
    # 从数据库中所有风格
    styles = await Style.all().order_by("id")
    list_out = [
        {
            "id": style.id,
            "name": style.name or "",
            "fengge": style.fengge or "",
            "create_time": style.create_time.strftime("%Y-%m-%d %H:%M:%S") if style.create_time else None
        }
        for style in styles
    ]
    # 返回风格列表
    return {"code": 200, "message": "成功", "data": {"styles": list_out}}


class GenerateCoverBody(BaseModel):
    """AI 生成封面请求体"""
    title_id: int
    prompt: str                     # 风格提示词


class SaveCoverImageBody(BaseModel):
    """从素材库保存封面图"""
    title_id: int
    image_url: str


class SaveMaterialImageBody(BaseModel):
    """从素材库保存正文图"""
    title_id: int
    image_url: str


class UploadImageByUrlBody(BaseModel):
    """通过网络 URL 上传图片"""
    title_id: int
    image_url: str
    image_type: int = 0  # 0=正文图, 1=封面图


class UpdateTitleBody(BaseModel):
    """修改标题与文案"""
    title: str = ""
    content: str = ""


class PublishBody(BaseModel):
    """发布笔记请求体"""
    title_id: int                    # 标题 ID
    account_ids: List[int]           # 选中的小红书账号 ID 列表


# 线程池，用于执行 Playwright 同步代码
playwright_pool = ThreadPoolExecutor(max_workers=3)

@router.get("/models")
async def get_models(
    model_type: Optional[str] = Query(None, description="模型类型：text=文本生成，image=图像生成"),
    user_id: int = Depends(get_current_user_id)
):
    """
    获取 AI 模型列表
    """
    qs = AIModel.filter(status=1)
    if model_type:
        qs = qs.filter(type=model_type)
    models = await qs.order_by("id")

    result = [{
        "id": m.id,
        "name": m.name,
        "type": m.type,
        "version": m.version,
        "description": m.description,
        "status": m.status,
        "created_at": m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else None
    } for m in models]

    return {
        "code": 200,
        "message": "查询成功",
        "data": {"models": result}
    }


@router.post("/cover")
async def generate_cover(
    body: GenerateCoverBody,
    user_id: int = Depends(get_current_user_id)
):
    """
    调用 AI 生成封面图 → 上传 OSS → 写入 t_title_images
    """
    # 验证风格提示词
    prompt = (body.prompt or "").strip()
    if not prompt:
        return {"code": 400, "message": "请传入风格提示词", "data": None}

    # 验证标题是否存在
    title = await Title.get_or_none(id=body.title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    # 验证标题所属板块是否属于当前用户
    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    # 1. 构建提示词并生成图片
    try:
        full_prompt = generate_cover_prompt(
            title=title.title,
            style_description=prompt,
            include_text=True,
        )
        image_url = generate_image(prompt=full_prompt)
    except Exception as e:
        return {"code": 500, "message": f"生成封面图失败: {e}", "data": None}

    if not image_url:
        return {"code": 500, "message": "图片生成未返回结果", "data": None}

    # 2. 上传到 OSS
    try:
        upload_result = upload_image_from_url(image_url=image_url)
        oss_url = upload_result["url"]
    except Exception as e:
        return {"code": 500, "message": f"上传封面图失败: {e}", "data": None}

    # 3. 写入数据库（已有则替换，无则新建）
    existing = await TitleImage.filter(title_id=body.title_id, image_type=1).first()
    if existing:
        existing.image_url = oss_url
        existing.created_at = datetime.now()
        await existing.save()
        image_id = existing.id
    else:
        created = await TitleImage.create(
            user_id=user_id,
            title_id=body.title_id,
            image_url=oss_url,
            image_type=1,        # 封面图
            sort_order=0,
        )
        image_id = created.id

    return {
        "code": 200,
        "message": "成功",
        "data": {"image_url": oss_url, "image_id": image_id},
    }


# ---------- 封面图查询 / 上传 ----------

@router.get("/covers/{title_id}")
async def get_title_cover(
    title_id: int = PathParam(..., description="标题 ID"),
    user_id: int = Depends(get_current_user_id),
):
    """获取标题的封面图"""
    title = await Title.get_or_none(id=title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    cover = await TitleImage.filter(title_id=title_id, image_type=1).first()
    return {"code": 200, "message": "成功", "data": {"covers": cover}}


@router.post("/cover/upload")
async def upload_cover_image(
    file: UploadFile = File(...),
    title_id: int = Query(...),
    user_id: int = Depends(get_current_user_id),
):
    """上传封面图（接收前端文件）→ OSS → 写入数据库"""
    if not file.content_type or not file.content_type.startswith("image/"):
        return {"code": 400, "message": "请上传图片文件", "data": None}

    # 写入临时文件
    # 1.获取suffix后缀
    suffix = Path(file.filename).suffix
    # 2.创建临时文件，并获取临时文件路径，最后写入文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = tmp.name
        # content = await file.read()
        # tmp.write(content)
        for chunk in file.iter_content(chunk_size=8192):
            tmp.write(chunk)

    try:
        upload_result = upload_image(tmp_path)
        oss_url = upload_result["url"]
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    # 已有封面则替换，无则新建
    existing = await TitleImage.filter(title_id=title_id, image_type=1).first()
    if existing:
        existing.image_url = oss_url
        await existing.save()
        image_id = existing.id
    else:
        created = await TitleImage.create(
            user_id=user_id,
            title_id=title_id,
            image_url=oss_url,
            image_type=1,
            sort_order=0,
        )
        image_id = created.id

    return {"code": 200, "message": "上传成功", "data": {"image_url": oss_url, "image_id": image_id}}


@router.post("/cover-image")
async def save_cover_image(
    body: SaveCoverImageBody,
    user_id: int = Depends(get_current_user_id),
):
    """从素材库选择图片设为封面图"""
    title = await Title.get_or_none(id=body.title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    existing = await TitleImage.filter(title_id=body.title_id, image_type=1).first()
    if existing:
        existing.image_url = body.image_url
        await existing.save()
        image_id = existing.id
    else:
        created = await TitleImage.create(
            user_id=user_id,
            title_id=body.title_id,
            image_url=body.image_url,
            image_type=1,
            sort_order=0,
        )
        image_id = created.id

    return {"code": 200, "message": "成功", "data": {"image_url": body.image_url, "image_id": image_id}}


# ---------- 正文图上传 / 查询 / 删除 ----------

@router.post("/image/upload")
async def upload_content_image(
    file: UploadFile = File(...),
    title_id: int = Query(...),
    user_id: int = Depends(get_current_user_id),
):
    """上传正文图 → OSS → 写入 t_title_images"""
    if not file.content_type or not file.content_type.startswith("image/"):
        return {"code": 400, "message": "请上传图片文件", "data": None}

    title = await Title.get_or_none(id=title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    suffix = Path(file.filename).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = tmp.name
        content = await file.read()
        tmp.write(content)

    try:
        upload_result = upload_image(tmp_path)
        oss_url = upload_result["url"]
    except Exception as e:
        return {"code": 500, "message": f"上传图片失败: {e}", "data": None}
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    # sort_order = 已有正文图最大 sort_order + 1
    max_order_row = await TitleImage.filter(
        title_id=title_id, image_type=0,
    ).order_by("-sort_order").first()
    next_order = (max_order_row.sort_order + 1) if max_order_row else 1

    created = await TitleImage.create(
        user_id=user_id,
        title_id=title_id,
        image_url=oss_url,
        image_type=0,            # 正文图
        sort_order=next_order,
    )

    return {"code": 200, "message": "上传成功", "data": {"image_url": oss_url, "image_id": created.id}}


@router.post("/image/upload-url")
async def upload_content_image_by_url(
    body: UploadImageByUrlBody,
    user_id: int = Depends(get_current_user_id),
):
    """通过网络 URL 上传图片 → OSS → 写入 t_title_images"""
    title = await Title.get_or_none(id=body.title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    try:
        upload_result = upload_image_from_url(image_url=body.image_url)
        oss_url = upload_result["url"]
    except Exception as e:
        return {"code": 500, "message": f"上传图片失败: {e}", "data": None}

    if body.image_type == 1:
        # 封面图：已有则替换，无则新建
        existing = await TitleImage.filter(title_id=body.title_id, image_type=1).first()
        if existing:
            existing.image_url = oss_url
            existing.created_at = datetime.now()
            await existing.save()
            return {"code": 200, "message": "上传成功", "data": {"image_url": oss_url, "image_id": existing.id}}
        else:
            created = await TitleImage.create(
                user_id=user_id,
                title_id=body.title_id,
                image_url=oss_url,
                image_type=1,
                sort_order=0,
            )
            return {"code": 200, "message": "上传成功", "data": {"image_url": oss_url, "image_id": created.id}}
    else:
        # 正文图：追加
        max_order_row = await TitleImage.filter(
            title_id=body.title_id, image_type=0,
        ).order_by("-sort_order").first()
        next_order = (max_order_row.sort_order + 1) if max_order_row else 1

        created = await TitleImage.create(
            user_id=user_id,
            title_id=body.title_id,
            image_url=oss_url,
            image_type=0,
            sort_order=next_order,
        )
        return {"code": 200, "message": "上传成功", "data": {"image_url": oss_url, "image_id": created.id}}


@router.get("/images/{title_id}")
async def get_title_images(
    title_id: int = PathParam(..., description="标题 ID"),
    user_id: int = Depends(get_current_user_id),
):
    """获取标题的正文图列表"""
    images = await TitleImage.filter(title_id=title_id, image_type=0).order_by("sort_order")
    return {
        "code": 200,
        "message": "成功",
        "data": {
            "images": [
                {"id": img.id, "image_url": img.image_url, "sort_order": img.sort_order}
                for img in images
            ]
        },
    }


@router.delete("/image/{image_id}")
async def delete_content_image(
    image_id: int = PathParam(..., description="图片 ID"),
    user_id: int = Depends(get_current_user_id),
):
    """删除正文图"""
    image_row = await TitleImage.filter(id=image_id, user_id=user_id, image_type=0).first()
    if not image_row:
        return {"code": 404, "message": "图片不存在或无权限", "data": None}
    await image_row.delete()
    return {"code": 200, "message": "删除成功", "data": None}


@router.post("/material-image")
async def save_material_image(
    body: SaveMaterialImageBody,
    user_id: int = Depends(get_current_user_id),
):
    """从素材库选择图片追加为正文图"""
    title = await Title.get_or_none(id=body.title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    max_order_row = await TitleImage.filter(
        title_id=body.title_id, image_type=0,
    ).order_by("-sort_order").first()
    next_order = (max_order_row.sort_order + 1) if max_order_row else 1

    created = await TitleImage.create(
        user_id=user_id,
        title_id=body.title_id,
        image_url=body.image_url,
        image_type=0,
        sort_order=next_order,
    )

    return {"code": 200, "message": "成功", "data": {"image_url": created.image_url, "image_id": created.id}}


# ---------- 修改标题与文案 ----------

@router.put("/title/{title_id}")
async def update_title(
    title_id: int = PathParam(..., description="标题 ID"),
    body: UpdateTitleBody = Body(...),
    user_id: int = Depends(get_current_user_id),
):
    """发布前最后一次修改标题和文案"""
    title = await Title.get_or_none(id=title_id)
    if not title:
        return {"code": 404, "message": "标题不存在", "data": None}

    section = await Section.get_or_none(id=title.section_id)
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权操作该标题", "data": None}

    title.title = (body.title or "").strip() or title.title
    title.content = (body.content or "").strip() or title.content
    await title.save()

    return {"code": 200, "message": "成功", "data": {"id": title_id}}


@router.post("/publish-xiaohongshu")
async def publish_title(
    body: PublishBody,
    user_id: int = Depends(get_current_user_id),
):
    """
    发布笔记到小红书（支持多账号同时发布）
    """
    # 验证账号列表不能为空
    if not body.account_ids:
        return {"code": 400, "message": "请选择至少一个发布账号", "data": None}

    # 验证标题是否存在
    title_row = await Title.filter(id=body.title_id).first()
    if not title_row:
        return {"code": 404, "message": "标题不存在", "data": None}

    # 验证标题所属板块属于当前用户
    section = await Section.filter(id=title_row.section_id).first()
    if not section or section.user_id != user_id:
        return {"code": 403, "message": "无权限发布该标题", "data": None}

    # 获取标题对应的所有图片（正文图 + 封面图）
    title_images = await TitleImage.filter(title_id=body.title_id).order_by("sort_order")
    if not title_images:
        return {"code": 400, "message": "该标题下没有图片，请先上传图片", "data": None}

    # 构建图片 URL 列表
    image_urls = [img.image_url for img in title_images]
    note_title = title_row.title or ""
    note_content = title_row.content or ""

    results = []
    loop = asyncio.get_running_loop()

    for account_id in body.account_ids:
        account_row = await XhsAccount.filter(id=account_id, user_id=user_id).first()
        if not account_row:
            results.append({
                "account_id": account_id, "account_name": "",
                "success": False, "msg": "账号不存在或无权限",
            })
            continue

        sync_func = functools.partial(
            publish_xhs_note,
            a1=account_row.a1,
            web_session=account_row.web_session,
            title=note_title,
            content=note_content,
            image_urls=image_urls,
        )

        try:
            publish_result = await loop.run_in_executor(playwright_pool, sync_func)
            logger.info(f"[publish] account={account_id} result={publish_result}")
        except Exception as e:
            logger.error(f"[publish] account={account_id} exception: {e}")
            publish_result = {"success": False, "msg": f"发布异常: {repr(e)}", "note_url": None, "data": None}

        if publish_result.get("success"):
            record = await PublishRecord.create(
                user_id=user_id,
                title_id=body.title_id,
                title_title=note_title,
                xhs_id=account_id,
                xhs_name=account_row.name,
                note_url=publish_result.get("note_url", ""),
                platform=1,
                publish_status=2,
                publish_time=datetime.now(),
                content=note_content,
            )
            for img in title_images:
                await PublishImage.create(
                    publish_id=record.id,
                    image_id=img.id,
                    image_url=img.image_url,
                    image_type=img.image_type,
                    sort_order=img.sort_order,
                )
            title_row.status = "2"
            await title_row.save()

            # 发布成功后自动存入素材库（去重）
            existing_text = await MaterialText.filter(content=note_content).first()
            if not existing_text:
                await MaterialText.create(
                    user_id=user_id,
                    title=note_title,
                    content=note_content,
                )
            for img in title_images:
                existing_img = await MaterialImage.filter(image_url=img.image_url).first()
                if not existing_img:
                    await MaterialImage.create(user_id=user_id, image_url=img.image_url)

            results.append({
                "account_id": account_id,
                "account_name": account_row.name,
                "success": True,
                "msg": "发布成功",
                "publish_id": record.id,
                "note_url": publish_result.get("note_url", ""),
            })
        else:
            await PublishRecord.create(
                user_id=user_id,
                title_id=body.title_id,
                xhs_id=account_id,
                platform=1,
                publish_status=3,
                content=note_content,
            )
            results.append({
                "account_id": account_id,
                "account_name": account_row.name,
                "success": False,
                "msg": publish_result.get("msg", "发布失败"),
            })

    success_count = sum(1 for r in results if r["success"])
    fail_count = len(results) - success_count
    message = f"发布完成：成功 {success_count} 条，失败 {fail_count} 条"

    return {"code": 200, "message": message, "data": {"results": results}}