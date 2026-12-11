# SPDX-License-Identifier: Apache-2.0

"""导出日志、运行目录和 RPC 连接工具。"""

from rua_harness.utils.convert_arrays_to_numpy import to_numpy_tree
from rua_harness.utils.rpc import RpcClient, RpcError, make_rpc_client, parse_endpoint
from rua_harness.utils.rpc.socket_rpc import SocketRpcClient, SocketRpcServer
from rua_harness.utils.run_logging import get_logger, get_output_dir, init_output_dir
from rua_harness.utils.substitute_template_variables import default_variables, substitute, substitute_text

__all__ = [
    "RpcClient",
    "RpcError",
    "SocketRpcClient",
    "SocketRpcServer",
    "make_rpc_client",
    "parse_endpoint",
    "default_variables",
    "get_logger",
    "get_output_dir",
    "init_output_dir",
    "substitute",
    "substitute_text",
    "to_numpy_tree",
]
