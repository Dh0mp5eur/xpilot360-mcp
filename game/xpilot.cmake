# Test builds only, never in a release. In the game's CMakeLists.txt, after its target:
#   if(XPILOT_DIR)
#     include(${XPILOT_DIR}/game/xpilot.cmake)
#     xpilot_add(default)
#   endif()
# No line of the game changes: its calls to these three functions go through ours.
set(XPILOT_GAME_DIR ${CMAKE_CURRENT_LIST_DIR})
function(xpilot_add target)
  target_sources(${target} PRIVATE ${XPILOT_GAME_DIR}/xdev_pad.c ${XPILOT_GAME_DIR}/xdev_control.c)
  target_link_options(${target} PRIVATE
    -Wl,--wrap=XamInputGetState,--wrap=xsdk_present_begin,--wrap=xsdk_present_end)
  message(STATUS "xpilot360-mcp : test build, never publish it")
endfunction()
