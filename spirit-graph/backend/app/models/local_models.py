"""
本地模型实现
"""

import requests
import json
from typing import Optional, List, Generator, Mapping, Any
from langchain.llms.base import LLM
from langchain.embeddings.base import Embeddings


class LocalQwenLLM(LLM):
    """本地Qwen LLM实现"""
    base_url: str
    model_name: str = "default-model"
    model_kwargs: Optional[Mapping[str, Any]] = None

    @property
    def _llm_type(self) -> str:
        return "local_chat"

    def _call(self, prompt: str, stop: Optional[List[str]] = None, run_manager=None, **kwargs) -> str:
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 2000,
            "temperature": 0.1,  # 降低温度以获得更稳定的输出
            "top_p": 0.9,
            "top_k": 50,
            "min_p": 0,
            "chat_template_kwargs": {"enable_thinking": False},
            **(self.model_kwargs or {})
        }

        url = f"{self.base_url}/v1/chat/completions"
        print(f"🌐 调用本地LLM API: {url}")
        print(f"📋 请求模型: {self.model_name}")
        print(f"📤 请求数据: {json.dumps(payload, ensure_ascii=False, indent=2)}")

        try:
            response = requests.post(
                url,
                headers=headers,
                data=json.dumps(payload),
                timeout=60
            )
            print(f"📡 响应状态码: {response.status_code}")
            print(f"📄 响应头: {dict(response.headers)}")
            
            if response.status_code != 200:
                print(f"❌ 响应内容: {response.text}")
                
            response.raise_for_status()
            result = response.json()
            print(f"✅ 响应结果: {json.dumps(result, ensure_ascii=False, indent=2)}")
            
            if "choices" in result and result["choices"]:
                return result["choices"][0]["message"]["content"]
            else:
                raise ValueError("返回结果格式不正确")
        except Exception as e:
            print(f"❌ 本地LLM调用失败: {str(e)}")
            raise RuntimeError(f"本地LLM调用失败: {str(e)}")

    def stream(self, prompt: str, stop: Optional[List[str]] = None) -> Generator[str, None, None]:
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1000,
            "temperature": 0.7,
            "top_p": 0.8,
            "top_k": 20,
            "min_p": 0,
            "stream": True,
            **(self.model_kwargs or {})
        }

        try:
            with requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers=headers,
                data=json.dumps(payload),
                stream=True,
                timeout=60
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    line = line.decode("utf-8").lstrip("data: ").strip()
                    if line == "[DONE]":
                        break
                    chunk = json.loads(line)
                    content = chunk["choices"][0]["delta"].get("content", "")
                    if content:
                        yield content
        except Exception as e:
            raise RuntimeError(f"本地LLM流式调用失败: {str(e)}")


class LocalBCEEmbeddings(Embeddings):
    """本地BCE嵌入模型实现"""
    
    def __init__(
        self,
        base_url: str,
        model_name: str = "bce-embedding-base_v1",
        timeout: int = 60,
        max_retries: int = 2
    ):
        self.base_url = self._normalize_base_url(base_url)
        self.model_name = model_name
        self.timeout = timeout
        self.max_retries = max_retries

    def _normalize_base_url(self, base_url: str) -> str:
        """标准化base_url格式"""
        from urllib.parse import urlparse, urlunparse
        parsed = urlparse(base_url)
        normalized = urlunparse((parsed.scheme, parsed.netloc, '', '', '', ''))
        return normalized.rstrip('/')

    def embed_query(self, text: str) -> List[float]:
        """生成单句嵌入"""
        return self.embed_documents([text])[0]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """批量生成嵌入"""
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "input": texts
        }

        url = f"{self.base_url}/v1/embeddings"
        print(f"🌐 调用本地嵌入API: {url}")
        print(f"📋 请求模型: {self.model_name}")
        print(f"📤 请求数据: {json.dumps(payload, ensure_ascii=False, indent=2)}")

        for attempt in range(self.max_retries + 1):
            try:
                print(f"🔄 尝试第 {attempt + 1} 次调用...")
                response = requests.post(
                    url,
                    headers=headers,
                    data=json.dumps(payload),
                    timeout=self.timeout
                )

                print(f"📡 响应状态码: {response.status_code}")
                print(f"📄 响应头: {dict(response.headers)}")
                
                if response.status_code != 200:
                    print(f"❌ 响应内容: {response.text}")

                try:
                    response.raise_for_status()
                except requests.exceptions.HTTPError as e:
                    error_msg = f"HTTP错误: {str(e)}"
                    if response.status_code == 404:
                        error_msg += f"，请检查URL是否正确: {url}"
                    elif response.status_code == 400:
                        error_msg += f"，请求参数错误: {response.text}"
                    elif response.status_code == 500:
                        error_msg += f"，服务端错误: {response.text}"
                    print(f"❌ {error_msg}")
                    raise RuntimeError(error_msg)

                result = response.json()

                if "data" not in result:
                    raise ValueError("嵌入模型响应缺少'data'字段")
                if not isinstance(result["data"], list):
                    raise ValueError("'data'字段必须是列表类型")

                embeddings = []
                for item in result["data"]:
                    if "embedding" not in item:
                        raise ValueError("嵌入项缺少'embedding'字段")
                    if not isinstance(item["embedding"], list) or not all(
                            isinstance(x, float) for x in item["embedding"]):
                        raise ValueError("'embedding'必须是浮点数列表")
                    embeddings.append(item["embedding"])

                return embeddings

            except requests.exceptions.Timeout:
                if attempt < self.max_retries:
                    continue
                raise RuntimeError(f"调用超时（{self.timeout}秒），模型可能仍在加载中")
            except requests.exceptions.ConnectionError:
                raise RuntimeError(f"无法连接到服务，请检查地址: {self.base_url}")
            except Exception as e:
                if attempt < self.max_retries:
                    continue
                raise RuntimeError(f"本地BCE嵌入模型调用失败: {str(e)}")

        raise RuntimeError(f"经过{self.max_retries + 1}次尝试后仍调用失败")