"""清理本轮记忆检索状态，直接放行最终答复。"""

import json

from memory_hook_common import read_payload, remove_state


if __name__ == "__main__":
    remove_state(read_payload())
    print(json.dumps({"continue": True}))
