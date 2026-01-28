#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
加密 HLS 视频下载器 - 支持 AES-128 解密
仅用于学习目的
"""

import requests
import re
import os
from Crypto.Cipher import AES
from urllib.parse import urljoin
import time
from concurrent.futures import ThreadPoolExecutor, as_completed


class EncryptedHLSDownloader:
    """加密 HLS 视频下载器"""
    
    def __init__(self, m3u8_url, output_dir='downloads'):
        self.m3u8_url = m3u8_url
        self.output_dir = output_dir
        self.base_url = m3u8_url.rsplit('/', 1)[0] + '/'
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36 Edg/144.0.0.0',
            'Accept': '*/*',
            'Accept-Language': 'en,en-US;q=0.9,zh-CN;q=0.8,zh;q=0.7',
            'Referer': m3u8_url.rsplit('/', 1)[0]
        })
        
        os.makedirs(output_dir, exist_ok=True)
    
    def download_file(self, url, save_path=None):
        """下载文件"""
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            if save_path:
                with open(save_path, 'wb') as f:
                    f.write(response.content)
                return True
            else:
                return response.content
        except Exception as e:
            print(f"下载失败: {url} - {e}")
            return None
    
    def parse_m3u8(self, content):
        """解析 m3u8 文件"""
        lines = content.decode('utf-8').strip().split('\n')
        
        ts_urls = []
        key_info = None
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # 解析加密信息
            if line.startswith('#EXT-X-KEY'):
                # 提取 METHOD, URI, IV
                method_match = re.search(r'METHOD=([^,]+)', line)
                uri_match = re.search(r'URI="([^"]+)"', line)
                iv_match = re.search(r'IV=0x([0-9a-fA-F]+)', line)
                
                if method_match and uri_match:
                    key_uri = uri_match.group(1)
                    key_url = urljoin(self.base_url, key_uri)
                    
                    key_info = {
                        'method': method_match.group(1),
                        'url': key_url,
                        'iv': bytes.fromhex(iv_match.group(1)) if iv_match else None
                    }
                    print(f"发现加密: {key_info['method']}")
                    print(f"密钥 URL: {key_url}")
                    if key_info['iv']:
                        print(f"IV: {key_info['iv'].hex()}")
            
            # 提取 .ts 文件 URL
            elif line.startswith('http'):
                ts_urls.append(line)
            elif line.endswith('.ts'):
                ts_url = urljoin(self.base_url, line)
                ts_urls.append(ts_url)
        
        return {
            'ts_urls': ts_urls,
            'key_info': key_info
        }
    
    def download_key(self, key_url):
        """下载加密密钥"""
        print(f"\n下载加密密钥: {key_url}")
        key_data = self.download_file(key_url)
        
        if key_data:
            # 打印密钥的十六进制表示
            hex_key = ' '.join([f'{b:02X}' for b in key_data])
            print(f"密钥内容 (hex): {hex_key}")
            print(f"密钥长度: {len(key_data)} bytes")
            return key_data
        return None
    
    def decrypt_ts(self, encrypted_data, key, iv=None, index=0):
        """
        使用 AES-128 解密 .ts 文件
        
        Args:
            encrypted_data: 加密的数据
            key: AES 密钥 (16 bytes)
            iv: 初始化向量 (16 bytes),如果为 None 则使用片段索引
            index: 片段索引,用于生成默认 IV
        """
        try:
            # 如果没有指定 IV,使用片段索引作为 IV (HLS 标准)
            if iv is None:
                iv = index.to_bytes(16, byteorder='big')
            
            # 创建 AES 解密器
            cipher = AES.new(key, AES.MODE_CBC, iv)
            
            # 解密数据
            decrypted_data = cipher.decrypt(encrypted_data)
            
            # 移除 PKCS7 padding
            padding_len = decrypted_data[-1]
            if padding_len <= 16:
                decrypted_data = decrypted_data[:-padding_len]
            
            return decrypted_data
        except Exception as e:
            print(f"解密失败: {e}")
            return encrypted_data
    
    def download_and_decrypt_segment(self, url, index, key, iv, temp_dir):
        """下载并解密单个 .ts 片段"""
        filename = f"segment_{index:05d}.ts"
        encrypted_path = os.path.join(temp_dir, f"enc_{filename}")
        decrypted_path = os.path.join(temp_dir, filename)
        
        try:
            # 下载加密的 .ts 文件
            encrypted_data = self.download_file(url)
            if not encrypted_data:
                return (index, False, None)
            
            # 保存加密文件(可选,用于调试)
            # with open(encrypted_path, 'wb') as f:
            #     f.write(encrypted_data)
            
            # 解密
            decrypted_data = self.decrypt_ts(encrypted_data, key, iv, index)
            
            # 保存解密后的文件
            with open(decrypted_path, 'wb') as f:
                f.write(decrypted_data)
            
            return (index, True, decrypted_path)
            
        except Exception as e:
            print(f"处理片段 {index} 失败: {e}")
            return (index, False, None)
    
    def download(self, output_name='video', max_workers=5):
        """
        下载并解密完整的 HLS 视频
        
        Args:
            output_name: 输出文件名(不含扩展名)
            max_workers: 最大并发下载数
        """
        print(f"="*60)
        print(f"开始下载: {self.m3u8_url}")
        print(f"="*60)
        
        # 1. 下载 m3u8 播放列表
        print("\n步骤 1: 下载 m3u8 播放列表...")
        m3u8_content = self.download_file(self.m3u8_url)
        if not m3u8_content:
            print("下载 m3u8 失败!")
            return None
        
        # 2. 解析 m3u8
        print("\n步骤 2: 解析播放列表...")
        parsed = self.parse_m3u8(m3u8_content)
        ts_urls = parsed['ts_urls']
        key_info = parsed['key_info']
        
        if not ts_urls:
            print("未找到视频片段!")
            return None
        
        print(f"找到 {len(ts_urls)} 个视频片段")
        
        # 3. 下载加密密钥(如果需要)
        key = None
        iv = None
        if key_info:
            print("\n步骤 3: 下载加密密钥...")
            key = self.download_key(key_info['url'])
            iv = key_info['iv']
            if not key:
                print("下载密钥失败!")
                return None
        else:
            print("\n视频未加密")
        
        # 4. 创建临时目录
        temp_dir = os.path.join(self.output_dir, f"{output_name}_temp")
        os.makedirs(temp_dir, exist_ok=True)
        
        # 5. 并发下载并解密所有片段
        print(f"\n步骤 4: 下载并解密视频片段 (并发数: {max_workers})...")
        downloaded_files = [None] * len(ts_urls)
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            if key:
                # 加密视频:下载并解密
                futures = {
                    executor.submit(
                        self.download_and_decrypt_segment,
                        url, i, key, iv, temp_dir
                    ): i
                    for i, url in enumerate(ts_urls)
                }
            else:
                # 未加密视频:直接下载
                futures = {
                    executor.submit(
                        self.download_file,
                        url,
                        os.path.join(temp_dir, f"segment_{i:05d}.ts")
                    ): i
                    for i, url in enumerate(ts_urls)
                }
            
            completed = 0
            for future in as_completed(futures):
                if key:
                    index, success, file_path = future.result()
                    if success:
                        downloaded_files[index] = file_path
                    print(f"进度: {completed+1}/{len(ts_urls)} - {'成功' if success else '失败'}: segment_{index:05d}.ts")
                else:
                    index = futures[future]
                    success = future.result()
                    if success:
                        downloaded_files[index] = os.path.join(temp_dir, f"segment_{index:05d}.ts")
                    print(f"进度: {completed+1}/{len(ts_urls)} - {'成功' if success else '失败'}: segment_{index:05d}.ts")
                
                completed += 1
        
        # 6. 合并视频片段
        print(f"\n步骤 5: 合并视频片段...")
        output_file = os.path.join(self.output_dir, f"{output_name}.ts")
        
        try:
            with open(output_file, 'wb') as outfile:
                for i, file_path in enumerate(downloaded_files):
                    if file_path and os.path.exists(file_path):
                        with open(file_path, 'rb') as infile:
                            outfile.write(infile.read())
                    else:
                        print(f"警告: 片段 {i} 缺失")
            
            file_size = os.path.getsize(output_file) / 1024 / 1024
            print(f"\n✓ 下载完成: {output_file}")
            print(f"文件大小: {file_size:.2f} MB")
            
            # 7. 清理临时文件
            print("\n步骤 6: 清理临时文件...")
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)
            
            return output_file
            
        except Exception as e:
            print(f"合并失败: {e}")
            return None


def main():
    """主函数"""
    print("="*60)
    print("加密 HLS 视频下载器 - 学习示例")
    print("="*60)
    print()
    
    # 从 Request URL.ini 中提取的信息
    m3u8_url = "https://hn.bfvvs.com/play/hls/NbWVDoXa/index.m3u8"
    
    # 创建下载器实例
    downloader = EncryptedHLSDownloader(m3u8_url)
    
    # 下载视频
    output_file = downloader.download(
        output_name="encrypted_video",
        max_workers=5
    )
    
    if output_file:
        print("\n" + "="*60)
        print("下载成功!")
        print(f"视频文件: {output_file}")
        print()
        print("提示:")
        print("- 可以使用 VLC 或其他播放器打开 .ts 文件")
        print("- 如需转换为 MP4,可使用 ffmpeg:")
        print(f"  ffmpeg -i {output_file} -c copy output.mp4")
        print("="*60)
    else:
        print("\n下载失败!")
    
    print()
    print("技术要点:")
    print("-" * 60)
    print("1. HLS 加密: AES-128-CBC 模式")
    print("2. 密钥下载: enc.key (16 bytes)")
    print("3. IV 处理: 使用片段索引或指定的 IV")
    print("4. 解密方法: AES.MODE_CBC")
    print("5. Padding 移除: PKCS7 标准")
    print("="*60)


if __name__ == "__main__":
    # 需要安装: pip install pycryptodome
    try:
        main()
    except ImportError as e:
        print("错误: 缺少必要的库")
        print("请运行: pip install pycryptodome")
        print(f"详细错误: {e}")