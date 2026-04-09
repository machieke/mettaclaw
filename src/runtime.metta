; Runtime default capability selection wrappers.

(= (getDefaultCapability $capabilityType)
   (py-call (runtime.getDefault $capabilityType)))

(= (setDefaultCapability $capabilityType $implementationId)
   (py-call (runtime.setDefault $capabilityType $implementationId)))

; Generic runtime dispatch wrappers to avoid repeated py-call boilerplate.
(= (dispatch_default $target)
   (py-call (runtime.dispatch_default $target)))
(= (dispatch_default $target $arg1)
   (py-call (runtime.dispatch_default $target $arg1)))
(= (dispatch_default $target $arg1 $arg2)
   (py-call (runtime.dispatch_default $target $arg1 $arg2)))
(= (dispatch_default $target $arg1 $arg2 $arg3)
   (py-call (runtime.dispatch_default $target $arg1 $arg2 $arg3)))
(= (dispatch_default $target $arg1 $arg2 $arg3 $arg4)
   (py-call (runtime.dispatch_default $target $arg1 $arg2 $arg3 $arg4)))
(= (dispatch_default $target $arg1 $arg2 $arg3 $arg4 $arg5)
   (py-call (runtime.dispatch_default $target $arg1 $arg2 $arg3 $arg4 $arg5)))

(= (dispatch_component $componentId $target)
   (py-call (runtime.dispatch_component $target $componentId)))
(= (dispatch_component $componentId $target $arg1)
   (py-call (runtime.dispatch_component $target $componentId $arg1)))
(= (dispatch_component $componentId $target $arg1 $arg2)
   (py-call (runtime.dispatch_component $target $componentId $arg1 $arg2)))
(= (dispatch_component $componentId $target $arg1 $arg2 $arg3)
   (py-call (runtime.dispatch_component $target $componentId $arg1 $arg2 $arg3)))
(= (dispatch_component $componentId $target $arg1 $arg2 $arg3 $arg4)
   (py-call (runtime.dispatch_component $target $componentId $arg1 $arg2 $arg3 $arg4)))
