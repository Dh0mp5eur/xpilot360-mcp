# Test builds only, never in a release. In the game's CMakeLists.txt, after its target:
#   if(XPILOT_DIR)
#     include(${XPILOT_DIR}/jeu/xpilot.cmake)
#     xpilot_ajouter(default)
#   endif()
# No line of the game changes: its calls to these three functions go through ours.
set(XPILOT_JEU ${CMAKE_CURRENT_LIST_DIR})
function(xpilot_ajouter cible)
  target_sources(${cible} PRIVATE ${XPILOT_JEU}/xdev_pad.c ${XPILOT_JEU}/xdev_control.c)
  target_link_options(${cible} PRIVATE
    -Wl,--wrap=XamInputGetState,--wrap=xsdk_present_begin,--wrap=xsdk_present_end)
  message(STATUS "xpilot360-mcp : version d'essai, a ne jamais publier")
endfunction()
