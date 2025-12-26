"""
Copyright (C) 2025 YourName

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""

import os
import logging
import traceback
import aiohttp
from io import BytesIO
from typing import Optional
from PIL import Image, ImageFilter

from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger
import astrbot.api.message_components as Comp

from beeg_api.beeg_api import Client, Video

class BeegPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        self.client = None
        self.proxy = ""
        self.blur_level = 50

    async def initialize(self):
        """插件初始化"""
        # 获取配置
        config = self.context.get_config(umo=None)
        self.proxy = config.get("proxy", "")
        self.blur_level = config.get("blur_level", 50)
        
        # 初始化 beeg-api 客户端
        if Client is not None:
            self.client = Client()
            logger.info("Beeg 插件初始化成功")
        else:
            logger.warning("beeg-api 未安装，请运行 pip install beeg-api")

    async def terminate(self):
        """插件销毁"""
        self.client = None

    def _get_video_from_id(self, video_id: str) -> Optional[Video]:
        """从视频 ID 获取视频对象"""
        if self.client is None:
            return None
        try:
            # 构造 URL: https://beeg.com/{video_id}
            url = f"https://beeg.com/{video_id}"
            return self.client.get_video(url)
        except Exception as e:
            logger.error(f"获取视频失败: {e}")
            return None

    async def _download_and_blur_image(self, url: str) -> Optional[str]:
        """下载图片并应用模糊效果"""
        try:
            # 配置代理
            proxy = self.proxy if self.proxy else None
            
            async with aiohttp.ClientSession(trust_env=True) as session:
                async with session.get(url, proxy=proxy) as response:
                    if response.status == 200:
                        image_data = await response.read()
                        
                        # 打开图片
                        img = Image.open(BytesIO(image_data))
                        
                        # 应用模糊效果
                        if self.blur_level > 0:
                            # 计算模糊半径 (0-100 映射到 0-50)
                            blur_radius = int(self.blur_level / 2)
                            if blur_radius > 0:
                                img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
                        
                        # 保存到临时文件
                        temp_dir = os.path.join(os.path.dirname(__file__), "temp")
                        os.makedirs(temp_dir, exist_ok=True)
                        temp_path = os.path.join(temp_dir, f"beeg_cover_{os.urandom(8).hex()}.jpg")
                        img.save(temp_path, "JPEG")
                        
                        return temp_path
        except Exception as e:
            logger.error(f"下载或处理图片失败: {e}")
            return None

    @filter.command("beeg")
    async def beeg(self, event: AstrMessageEvent):
        """获取 Beeg 视频信息（包含封面和播放链接）"""
        message_str = event.message_str.strip()
        parts = message_str.split(maxsplit=1)
        
        if len(parts) < 2:
            yield event.plain_result("用法: /beeg <视频ID>\u200E")
            return
        
        video_id = parts[1].strip()
        
        video = self._get_video_from_id(video_id)
        if video is None:
            yield event.plain_result("获取视频信息失败，请检查 ID 是否正确或 beeg-api 是否已安装\u200E")
            return
        
        try:
            # 获取封面 URL
            cover_url = f"https://thumbs.externulls.com/videos/{video_id}/0.webp?size=480x270"
            
            # 获取 m3u8 基础 URL
            m3u8_url = video.m3u8_base_url
            
            # 下载并处理封面
            cover_path = await self._download_and_blur_image(cover_url)
            
            # 构建消息链
            chain = [
                Comp.Plain(f"""📹 视频信息
━━━━━━━━━━━━━━
📌 标题: {video.title}
🆔 ID: {video.video_id}
⏱️ 时长: {video.duration} 秒
🔑 Key: {video.key}
━━━━━━━━━━━━━━\u200E""")
            ]
            
            # 如果封面下载成功，添加到消息链
            if cover_path:
                chain.append(Comp.Image.fromFileSystem(cover_path))
                chain.append(Comp.Plain(f"封面已获取（打码程度: {self.blur_level}%）\u200E"))
            else:
                chain.append(Comp.Plain("下载封面失败\u200E"))
            
            # 添加播放链接
            chain.append(Comp.Plain(f"""🎬 视频播放链接
━━━━━━━━━━━━━━
🔗 M3U8 链接: {m3u8_url}
━━━━━━━━━━━━━━
提示: 请使用支持 m3u8 的播放器播放\u200E"""))
            
            yield event.chain_result(chain)
            
        except Exception as e:
            logger.error(f"获取视频信息出错: {e}")
            yield event.plain_result(f"获取视频信息时出错: {str(e)}\u200E")

    @filter.command("beeg_help")
    async def beeg_help(self, event: AstrMessageEvent):
        """显示帮助信息"""
        help_text = """📖 Beeg 插件帮助
━━━━━━━━━━━━━━
可用命令:
• /beeg <ID> - 获取视频信息（包含封面和播放链接）
• /beeg_help - 显示此帮助信息

配置项:
• proxy - 代理地址（用于访问 beeg.com）
• blur_level - 封面打码程度 (0-100)

━━━━━━━━━━━━━━\u200E"""
        yield event.plain_result(help_text)
