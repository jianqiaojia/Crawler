# 加密视频下载器使用说明

## 功能说明

这个脚本可以下载并解密使用 AES-128 加密的 HLS 视频。

## 安装依赖

```bash
pip install -r requirements.txt
```

主要依赖:
- `requests` - HTTP 请求
- `pycryptodome` - AES 解密
- `beautifulsoup4` - HTML 解析(可选)

## 使用方法

### 方法 1: 直接运行

```bash
python encrypted_video_downloader.py
```

脚本会自动:
1. 下载 m3u8 播放列表
2. 解析出所有 .ts 片段 URL
3. 下载加密密钥 (enc.key)
4. 并发下载所有 .ts 片段
5. 使用 AES-128 解密每个片段
6. 合并为完整视频

### 方法 2: 自定义 URL

修改 [`encrypted_video_downloader.py`](encrypted_video_downloader.py:366) 中的 URL:

```python
def main():
    # 修改这里的 URL
    m3u8_url = "你的m3u8地址"
    
    downloader = EncryptedHLSDownloader(m3u8_url)
    downloader.download(
        output_name="my_video",  # 输出文件名
        max_workers=5            # 并发下载数
    )
```

### 方法 3: 作为模块使用

```python
from encrypted_video_downloader import EncryptedHLSDownloader

# 创建下载器
downloader = EncryptedHLSDownloader(
    m3u8_url="https://example.com/video.m3u8",
    output_dir="my_downloads"
)

# 下载视频
output_file = downloader.download(
    output_name="my_video",
    max_workers=10
)

print(f"下载完成: {output_file}")
```

## 技术原理

### HLS 加密视频的结构

```
m3u8 播放列表
  ↓
包含加密信息:
  #EXT-X-KEY:METHOD=AES-128,URI="enc.key",IV=0x00...
  ↓
包含视频片段列表:
  plist0.ts (加密)
  plist1.ts (加密)
  plist2.ts (加密)
  ...
```

### 解密流程

```
1. 下载 m3u8
   ↓
2. 解析加密参数
   - METHOD: AES-128
   - URI: enc.key
   - IV: 初始化向量
   ↓
3. 下载密钥文件
   - enc.key (16 bytes)
   ↓
4. 下载加密的 .ts 文件
   ↓
5. AES-128-CBC 解密
   - Key: 从 enc.key 读取
   - IV: 从 m3u8 读取或使用片段索引
   - Mode: CBC
   ↓
6. 移除 PKCS7 Padding
   ↓
7. 保存解密后的 .ts 文件
   ↓
8. 合并所有片段
```

### AES-128 解密代码示例

```python
from Crypto.Cipher import AES

def decrypt_ts(encrypted_data, key, iv, index):
    # 如果没有指定 IV,使用片段索引
    if iv is None:
        iv = index.to_bytes(16, byteorder='big')
    
    # 创建 AES 解密器
    cipher = AES.new(key, AES.MODE_CBC, iv)
    
    # 解密
    decrypted_data = cipher.decrypt(encrypted_data)
    
    # 移除 PKCS7 padding
    padding_len = decrypted_data[-1]
    decrypted_data = decrypted_data[:-padding_len]
    
    return decrypted_data
```

## 从浏览器获取信息

### 1. 找到 m3u8 URL

**方法 A: Network 标签**
```
1. F12 打开开发者工具
2. Network 标签
3. 过滤: .m3u8
4. 播放视频
5. 看到类似: index.m3u8 的请求
6. 右键 → Copy → Copy URL
```

**方法 B: 元素检查**
```javascript
// 在 Console 执行
const video = document.querySelector('video');
console.log(video.src);
// 如果显示 blob:,说明使用了 MSE
// 需要在 Network 中找 .m3u8
```

### 2. 分析加密信息

下载 m3u8 文件后查看:

```
#EXTM3U
#EXT-X-VERSION:3
#EXT-X-KEY:METHOD=AES-128,URI="enc.key",IV=0x00000000000000000000000000000000
#EXTINF:10.0,
plist0.ts
#EXTINF:10.0,
plist1.ts
```

关键信息:
- **METHOD**: 加密方法 (AES-128)
- **URI**: 密钥文件路径
- **IV**: 初始化向量 (可选)

### 3. 获取密钥

```
1. Network 标签搜索 enc.key
2. 查看 Response
3. 右键 → Copy → Copy response
4. 或直接访问密钥 URL
```

## 输出文件

### 下载过程中的文件

```
downloads/
├── encrypted_video_temp/      # 临时目录
│   ├── segment_00000.ts       # 解密后的片段
│   ├── segment_00001.ts
│   └── ...
└── encrypted_video.ts         # 最终合并的视频
```

### 播放视频

```bash
# 方法 1: 直接播放 .ts 文件
vlc encrypted_video.ts

# 方法 2: 转换为 MP4
ffmpeg -i encrypted_video.ts -c copy encrypted_video.mp4

# 方法 3: 转换为 MP4 (重新编码,质量更好)
ffmpeg -i encrypted_video.ts -c:v libx264 -c:a aac encrypted_video.mp4
```

## 常见问题

### Q1: 下载失败或密钥错误?

**检查**:
- URL 是否正确
- 网络连接是否正常
- Referer 是否设置正确
- 密钥文件是否可访问

### Q2: 解密后视频无法播放?

**可能原因**:
1. IV 设置错误
2. 密钥不正确
3. 片段顺序错误
4. Padding 移除有问题

**解决方法**:
```python
# 尝试不同的 IV
# 1. 使用 m3u8 中指定的 IV
# 2. 使用片段索引作为 IV
# 3. 使用全 0 的 IV
iv = bytes(16)  # 16 个 0
```

### Q3: 如何提高下载速度?

```python
# 增加并发数
downloader.download(max_workers=10)  # 默认是 5

# 但要注意:
# - 太高可能被服务器限制
# - 消耗更多内存和带宽
```

### Q4: 内存占用太高?

**优化方法**:
```python
# 不保存临时文件,直接流式合并
# 或者分批下载和合并
```

## 法律声明

⚠️ **重要提醒**:

1. 本工具**仅用于技术学习和研究**
2. 不得用于下载受版权保护的内容
3. 使用前请确认:
   - 内容是否为公共领域
   - 是否有合法授权
   - 是否违反网站服务条款

4. 使用本工具产生的一切法律责任由使用者自行承担

## 技术参考

- [HLS 协议规范](https://tools.ietf.org/html/rfc8216)
- [AES 加密标准](https://en.wikipedia.org/wiki/Advanced_Encryption_Standard)
- [pycryptodome 文档](https://pycryptodome.readthedocs.io/)
- [ffmpeg 文档](https://ffmpeg.org/documentation.html)

## 相关文档

- [`chrome-debug-guide.md`](chrome-debug-guide.md) - Chrome 调试完整指南
- [`hls-technical-analysis.md`](hls-technical-analysis.md) - HLS 技术深度解析
- [`Request URL.ini`](Request%20URL.ini) - m3u8 请求示例
- [`Request2 URL.ini`](Request2%20URL.ini) - 密钥请求示例